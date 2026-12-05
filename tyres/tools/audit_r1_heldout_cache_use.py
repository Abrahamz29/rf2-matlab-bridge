"""Classify heldout cache differences after source PatchV1-axis repair."""

from __future__ import annotations

from dataclasses import replace
import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from compare_r1_linked_ring_coupling import body
from runtime_r1_engine import from_capture_setup, advance
from tgm_container_schema import inspect
from tyres.reconstruction.runtime_patch_axis_controls import patch_axis_controls
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint


def record_diff(source: bytes, native: bytes, index: int):
    at = index * 0x60
    # Pointer slots are process-address bindings; all other offsets are
    # source-visible cache state, including generation at +0x10.
    return [hex(i) for i in range(0x60)
            if not (i < 0x10 or 0x18 <= i < 0x30) and
            source[at + i] != native[at + i]]


def active_cache_references(pool: bytes, active: tuple[int, ...]):
    return sorted({struct.unpack_from('<H', pool, i * 0x108 + 0x62)[0]
                   for i in active})


def native_active_indices(capture: Path, step: int, manifest: dict,
                          native_force: dict):
    meta = load(capture, step, 'force_enter', manifest['runtime'],
                manifest['thread'])[0]
    base = int(next(r['address'] for r in meta['ranges']
                    if r['label'] == 'pool'), 16)
    raw = native_force['active']
    return tuple((struct.unpack_from('<Q', raw, i)[0] - base) // 0x108
                 for i in range(0, len(raw), 8))


def audit(prediction: Path, capture: Path) -> dict:
    prediction, capture = Path(prediction), Path(capture)
    frozen = json.loads(prediction.read_text())
    scene, state = from_capture_setup(Path(frozen['setup']),
        scenario=R1OperatingPoint(deflection_m=.04, slip_ratio=0.))
    before = json.loads((Path(frozen['setup']) / 'before.json').read_text())
    patch = patch_axis_controls(inspect(Path(before['target_tgm']))['patch_cases'])
    header = bytearray(state.header)
    for key, value in patch.items():
        struct.pack_into('<d', header, int(key, 16), value)
    state = replace(state, header=bytes(header))
    manifest = json.loads((capture / 'manifest.json').read_text())
    rows = []
    for step in range(1, 17):
        native_hub = load(capture, step, 'coupling_enter',
                          manifest['runtime'], manifest['thread'])[1]
        try:
            state, source = advance(scene, state, body(native_hub['coupled_body']),
                                    scene.force.dt)
        except Exception as exc:
            raise RuntimeError(f'Source advance failed at step {step}') from exc
        native = load(capture, step, 'force_leave',
                      manifest['runtime'], manifest['thread'])[1]
        source_count = state.cache['active_count']
        native_count = struct.unpack_from('<H', native['runtime_header'],
                                          0xdd2)[0]
        permutation = struct.unpack('<' +
            str(len(native['cache_indices']) // 2) + 'H',
            native['cache_indices'])
        native_used = tuple(permutation[:native_count])
        source_used = tuple(state.cache['permutation'][:source_count])
        native_active = native_active_indices(capture, step, manifest, native)
        source_referenced = active_cache_references(state.pool, state.active)
        native_referenced = active_cache_references(native['pool'], native_active)
        all_diffs = {i: record_diff(state.cache['allocation'],
                                    native['cache_records'], i)
                     for i in range(len(permutation))}
        rows.append(dict(step=step,
                         source_count=source_count,
                         native_count=native_count,
                         source_permutation=state.cache['permutation'],
                         native_permutation=permutation,
                         source_used_indices=source_used,
                         native_used_indices=native_used,
                         source_referenced_indices=source_referenced,
                         native_referenced_indices=native_referenced,
                         referenced_record_diffs={str(i): all_diffs[i]
                             for i in set(source_referenced) |
                             set(native_referenced) if all_diffs[i]},
                         active_record_diffs={str(i): all_diffs[i]
                             for i in set(source_used) | set(native_used)
                             if all_diffs[i]},
                         unused_record_diffs={str(i): all_diffs[i]
                             for i in set(range(len(permutation))) -
                             (set(source_used) | set(native_used))
                             if all_diffs[i]},
                         force=source['force']))
    return dict(capture=str(capture), rows=rows,
                repair='All 13 PatchV1 axis controls from source R headers; '
                       'old frozen prediction remains a failed holdout.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('prediction', type=Path)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = audit(a.prediction, a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps([(r['step'],r['source_used_indices'],
                       r['native_used_indices'],r['active_record_diffs'],
                       r['source_referenced_indices'],
                       r['native_referenced_indices'],
                       r['referenced_record_diffs'])
                      for r in result['rows'] if r['active_record_diffs'] or
                      r['source_used_indices'] != r['native_used_indices']]))
