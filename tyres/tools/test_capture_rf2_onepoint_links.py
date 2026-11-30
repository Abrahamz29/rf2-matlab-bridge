"""Decoder gates for a bounded same-call Fy link capture."""
import json
from pathlib import Path
import struct
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_rf2_onepoint_links as recorder


def _packet(forces):
    raw = bytearray(recorder.PAYLOAD_SIZE)
    for index, force in enumerate(forces):
        struct.pack_into('<3d', raw, index * recorder.STATE_SIZE, *force)
        struct.pack_into('<3d', raw, index * recorder.STATE_SIZE + 0x30, 0.1, 0.2, 0.3)
    struct.pack_into('<d', raw, recorder.STATE_BYTES + 0x08, 101325.0)
    raw[recorder.STATE_BYTES + 0x10] = 1
    struct.pack_into('<d', raw, recorder.STATE_BYTES + 0x18, 311325.0)
    return raw


def _case(tmp_path, monkeypatch):
    monkeypatch.setattr(recorder, 'COUNT', 2)
    monkeypatch.setattr(recorder, 'STATE_BYTES', 2 * recorder.STATE_SIZE)
    monkeypatch.setattr(recorder, 'PAYLOAD_SIZE', recorder.STATE_BYTES + recorder.CONTROL_BYTES)
    before = {'qsa': '0x10000', 'controller': '0x20000'}
    values = {'post_bulk': ((1., 0., 0.), (0., 0., 0.)),
              'pre_pressure': ((3., 0., 0.), (-4., 0., 0.))}
    for phase, forces in values.items():
        raw = _packet(forces)
        (tmp_path / (phase + '.bin')).write_bytes(raw)
        (tmp_path / (phase + '.json')).write_text(json.dumps({
            'kind': 'stage', 'phase': phase, 'qsa': before['qsa'],
            'controller': before['controller'], 'target_step': 24,
            'thread': 77, 'state_begin': '0x30000',
            'state_bytes': recorder.STATE_BYTES, 'control_begin': '0x10030',
            'control_bytes': recorder.CONTROL_BYTES,
            'total_bytes': len(raw), 'sha256': recorder.digest(raw),
            'bulk_rva': '0xba210', 'pressure_pre_rva': '0xb88c1',
        }), encoding='utf-8')
    (tmp_path / 'completion.json').write_text(json.dumps({
        'kind': 'complete', 'qsa': before['qsa'],
        'controller': before['controller'], 'target_step': 24,
        'thread': 77,
    }), encoding='utf-8')
    return before


def _rewrite(tmp_path, phase, mutate):
    path = tmp_path / (phase + '.bin')
    raw = bytearray(path.read_bytes())
    mutate(raw)
    path.write_bytes(raw)
    meta_path = tmp_path / (phase + '.json')
    meta = json.loads(meta_path.read_text())
    meta['sha256'] = recorder.digest(raw)
    meta_path.write_text(json.dumps(meta))


def test_same_call_link_delta_and_qsa_controls(tmp_path, monkeypatch):
    before = _case(tmp_path, monkeypatch)
    report = recorder.validate_capture(tmp_path, before)
    assert report['link_delta']['all_max_delta_n'] == 4.0
    assert report['link_delta']['all_mean_delta_n'] == 3.0
    assert report['qsa_controls']['outer_pressure_pa'] == 101325.0
    assert report['qsa_controls']['selected_inner_pressure_pa'] == 311325.0
    assert report['qsa_controls']['pressure_mode'] == 1


def test_nonforce_mutation_rejected(tmp_path, monkeypatch):
    before = _case(tmp_path, monkeypatch)
    _rewrite(tmp_path, 'pre_pressure', lambda raw: raw.__setitem__(0x30, raw[0x30] ^ 1))
    with pytest.raises(ValueError, match='Nonforce state changed'):
        recorder.validate_capture(tmp_path, before)


def test_control_epoch_change_rejected(tmp_path, monkeypatch):
    before = _case(tmp_path, monkeypatch)
    _rewrite(tmp_path, 'pre_pressure',
             lambda raw: struct.pack_into('<d', raw, recorder.STATE_BYTES + 0x18, 251325.0))
    with pytest.raises(ValueError, match='QSA controls changed'):
        recorder.validate_capture(tmp_path, before)


def test_wrong_step_rejected(tmp_path, monkeypatch):
    before = _case(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match='Exactly Fy step 24'):
        recorder.validate_capture(tmp_path, before, target_step=1)


def test_optional_live_profile_bytes(tmp_path, monkeypatch):
    before = _case(tmp_path, monkeypatch)
    monkeypatch.setattr(recorder, 'PROFILE_BYTES', 16)
    for phase in recorder.PHASES:
        path = tmp_path / (phase + '.bin')
        raw = path.read_bytes() + b'prepared-profile'
        assert len(raw) - recorder.PAYLOAD_SIZE == 16
        path.write_bytes(raw)
        meta_path = tmp_path / (phase + '.json')
        meta = json.loads(meta_path.read_text())
        meta.update(total_bytes=len(raw), sha256=recorder.digest(raw),
                    profile_bytes=16, profile_begin='0x40000')
        meta_path.write_text(json.dumps(meta))
    report = recorder.validate_capture(tmp_path, before)
    assert report['profile_bytes'] == 16
    assert report['profile_sha256'] == recorder.digest(b'prepared-profile')
    _rewrite(tmp_path, 'pre_pressure',
             lambda raw: raw.__setitem__(-1, raw[-1] ^ 1))
    with pytest.raises(ValueError, match='Prepared profile changed'):
        recorder.validate_capture(tmp_path, before)
