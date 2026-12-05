"""Find initial control lanes first consumed after the first R1 step."""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path

from analyze_r1_linked_wear_motion import load
from audit_r1_initial_header_sensitivity import signature
from compare_r1_linked_ring_coupling import body
from runtime_r1_engine import from_capture_setup, advance


def audit(folder: Path, ranges=((0x700, 0x800), (0x900, 0xa00),
                                (0x1200, 0x1300)), steps=2) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    scene, initial = from_capture_setup(folder)
    hubs = [body(load(folder, step, 'coupling_enter', manifest['runtime'],
                      manifest['thread'])[1]['coupled_body'])
            for step in range(1, steps + 1)]
    baseline = initial
    baselines = []
    for hub in hubs:
        baseline, row = advance(scene, baseline, hub, scene.force.dt)
        baselines.append(signature(baseline, row))
    rows = []
    for lo, hi in ranges:
        for offset in range(lo, hi, 8):
            changed = bytearray(initial.header)
            changed[offset:offset + 8] = bytes(8)
            if changed == initial.header:
                continue
            candidate = replace(initial, header=bytes(changed))
            first_difference = None
            error = None
            for step, hub in enumerate(hubs, 1):
                try:
                    candidate, row = advance(scene, candidate, hub,
                                             scene.force.dt)
                    if signature(candidate, row) != baselines[step - 1]:
                        first_difference = step
                        break
                except Exception as exc:
                    error = repr(exc)
                    first_difference = step
                    break
            rows.append(dict(offset=hex(offset), first_difference=first_difference,
                             error=error))
    return dict(capture=str(folder), tested=len(rows),
                delayed_lanes=[row for row in rows
                               if row['first_difference'] is not None and
                               row['first_difference'] > 1],
                rows=rows,
                scope=f'Individual 8-byte zero perturbations, {steps} prescribed steps')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--steps', type=int, default=2)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = audit(a.capture, steps=a.steps)
    a.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(tested=result['tested'],
                          delayed=len(result['delayed_lanes']),
                          offsets=[r['offset'] for r in result['delayed_lanes']])))
