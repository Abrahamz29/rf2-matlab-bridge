"""Locate first-step consumers of the native R1 initial control template."""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path

from analyze_r1_linked_wear_motion import load
from compare_r1_linked_ring_coupling import body
from runtime_r1_engine import from_capture_setup, advance


def signature(state, row):
    return (state.pool, state.active, state.sides['left'], state.sides['right'],
            state.ring, state.gas, state.cache['allocation'],
            state.cache['permutation'], row['force'], row['torque'])


def audit(folder: Path, granularity: int = 64) -> dict:
    if granularity not in (8, 16, 32, 64, 128):
        raise ValueError('Bounded granularity 8..128 required')
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    scene, state = from_capture_setup(folder)
    _, native_hub = load(folder, 1, 'coupling_enter', manifest['runtime'],
                         manifest['thread'])
    hub = body(native_hub['coupled_body'])
    baseline, base_row = advance(scene, state, hub, scene.force.dt)
    original = state.header
    rows = []
    for offset in range(0, len(original), granularity):
        end = min(offset + granularity, len(original))
        changed = bytearray(original)
        changed[offset:end] = bytes(end - offset)
        if changed == original:
            continue
        try:
            result, row = advance(scene, replace(state, header=bytes(changed)),
                                  hub, scene.force.dt)
            same = signature(result, row) == signature(baseline, base_row)
            rows.append(dict(start=hex(offset), end=hex(end),
                             affects_first_step=not same))
        except Exception as exc:
            rows.append(dict(start=hex(offset), end=hex(end),
                             exception=type(exc).__name__ + ': ' + str(exc)))
    return dict(capture=str(folder), granularity_bytes=granularity,
                tested_nonzero_ranges=len(rows),
                sensitive_ranges=[row for row in rows if row.get(
                    'affects_first_step') or 'exception' in row],
                rows=rows,
                scope='One-step zero perturbation only; unchanged output does not '
                      'prove that a field is unused for other scenes/steps.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--granularity', type=int, default=64)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = audit(a.capture, a.granularity)
    a.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(tested=result['tested_nonzero_ranges'],
                          sensitive=len(result['sensitive_ranges'])), indent=2))
