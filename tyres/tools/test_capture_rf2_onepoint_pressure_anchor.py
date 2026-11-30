"""Decoder gates for a bounded three-phase Fy force-call capture."""
import json
from pathlib import Path
import struct
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture_rf2_onepoint_pressure_anchor as recorder


def _packet(forces):
    raw = bytearray(recorder.COUNT * recorder.STATE_SIZE)
    for index, force in enumerate(forces):
        struct.pack_into('<3d', raw, index * recorder.STATE_SIZE, *force)
        struct.pack_into('<3d', raw, index * recorder.STATE_SIZE + 0x30,
                         0.1, 0.2, 0.3)
        struct.pack_into('<d', raw, index * recorder.STATE_SIZE + 0x48, 1.0)
    return raw


def _case(tmp_path, monkeypatch):
    monkeypatch.setattr(recorder, 'COUNT', 2)
    monkeypatch.setattr(recorder, 'PAYLOAD_SIZE', 2 * recorder.STATE_SIZE)
    before = {'qsa': '0x10000', 'controller': '0x20000'}
    values = {
        'pre_pressure': ((1., 0., 0.), (0., 0., 0.)),
        'pre_anchor': ((3., 0., 0.), (-4., 0., 0.)),
        'post_anchor': ((8., 0., 0.), (-4., 0., 0.)),
    }
    for phase, forces in values.items():
        raw = _packet(forces)
        (tmp_path / (phase + '.bin')).write_bytes(raw)
        (tmp_path / (phase + '.json')).write_text(json.dumps({
            'kind': 'stage', 'phase': phase, 'qsa': before['qsa'],
            'controller': before['controller'], 'target_step': 24,
            'thread': 77, 'state_begin': '0x30000',
            'total_bytes': len(raw), 'sha256': recorder.digest(raw),
            'pressure_pre_rva': '0xb88c1', 'anchor_pre_rva': '0xb8dfc',
            'anchor_post_rva': '0xb9015',
        }), encoding='utf-8')
    (tmp_path / 'completion.json').write_text(json.dumps({
        'kind': 'complete', 'qsa': before['qsa'],
        'controller': before['controller'], 'target_step': 24,
        'thread': 77,
    }), encoding='utf-8')
    return before


def test_same_call_pressure_and_anchor_deltas(tmp_path, monkeypatch):
    before = _case(tmp_path, monkeypatch)
    report = recorder.validate_capture(tmp_path, before)
    assert report['delta']['pressure']['all_max_delta_n'] == 4.0
    assert report['delta']['anchor']['all_max_delta_n'] == 5.0
    assert report['delta']['pressure']['all_mean_delta_n'] == 3.0
    assert report['delta']['anchor']['all_mean_delta_n'] == 2.5
    assert report['delta']['anchor']['largest_endpoint_deltas'][0]['node'] == 0


def test_nonforce_mutation_rejected(tmp_path, monkeypatch):
    before = _case(tmp_path, monkeypatch)
    path = tmp_path / 'pre_anchor.bin'
    raw = bytearray(path.read_bytes())
    raw[0x30] ^= 1
    path.write_bytes(raw)
    meta_path = tmp_path / 'pre_anchor.json'
    meta = json.loads(meta_path.read_text())
    meta['sha256'] = recorder.digest(raw)
    meta_path.write_text(json.dumps(meta))
    with pytest.raises(ValueError, match='Nonforce state changed'):
        recorder.validate_capture(tmp_path, before)


def test_wrong_step_rejected(tmp_path, monkeypatch):
    before = _case(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match='Exactly Fy step 24'):
        recorder.validate_capture(tmp_path, before, target_step=1)
