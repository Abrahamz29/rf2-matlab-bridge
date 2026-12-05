"""Check whether sparse first-step control lanes suffice for sixteen steps."""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path

from analyze_r1_linked_wear_motion import load
from audit_r1_initial_header_sensitivity import signature
from compare_r1_linked_ring_coupling import body
from runtime_r1_engine import from_capture_setup, advance


def audit(folder: Path, sensitivity: Path,
          retain_sector_structure=False, retain_sector_region=False,
          retain_ranges=(), max_steps=16) -> dict:
    folder, sensitivity = Path(folder), Path(sensitivity)
    mask = json.loads(sensitivity.read_text())
    if mask['granularity_bytes'] != 8 or Path(mask['capture']) != folder:
        raise ValueError('Matching 8-byte sensitivity report required')
    scene, baseline = from_capture_setup(folder)
    sparse = bytearray(len(baseline.header))
    retained = []
    for row in mask['sensitive_ranges']:
        lo, hi = int(row['start'], 16), int(row['end'], 16)
        sparse[lo:hi] = baseline.header[lo:hi]
        retained.append(lo)
    if retain_sector_structure:
        for i in range(8):
            at = 0x400 + i * 0x60
            sparse[at:at + 0x18] = baseline.header[at:at + 0x18]
    if retain_sector_region:
        sparse[0x3f0:0x700] = baseline.header[0x3f0:0x700]
    for lo, hi in retain_ranges:
        if not 0 <= lo < hi <= len(sparse):
            raise ValueError('Retain range outside initial header')
        sparse[lo:hi] = baseline.header[lo:hi]
    candidate = replace(baseline, header=bytes(sparse))
    manifest = json.loads((folder / 'manifest.json').read_text())
    rows = []
    for step in range(1, max_steps + 1):
        _, native_hub = load(folder, step, 'coupling_enter',
                             manifest['runtime'], manifest['thread'])
        hub = body(native_hub['coupled_body'])
        baseline, base_row = advance(scene, baseline, hub, scene.force.dt)
        try:
            candidate, test_row = advance(scene, candidate, hub,
                                          scene.force.dt)
            same = signature(candidate, test_row) == signature(baseline,
                                                                base_row)
            header_diff_lanes = [hex(i) for i in range(0, len(baseline.header), 8)
                                 if baseline.header[i:i + 8] !=
                                    candidate.header[i:i + 8]]
            rows.append(dict(step=step, same_physical_state=same,
                             header_diff_lanes=header_diff_lanes,
                             component_exact=dict(pool=candidate.pool == baseline.pool,
                                 active=candidate.active == baseline.active,
                                 left=candidate.sides['left'] == baseline.sides['left'],
                                 right=candidate.sides['right'] == baseline.sides['right'],
                                 ring=candidate.ring == baseline.ring,
                                 gas=candidate.gas == baseline.gas,
                                 cache=candidate.cache == baseline.cache,
                                 force=test_row['force'] == base_row['force'],
                                 torque=test_row['torque'] == base_row['torque'])))
            if not same:
                break
        except Exception as exc:
            rows.append(dict(step=step, exception=repr(exc)))
            break
    return dict(capture=str(folder), retained_lanes=[hex(x) for x in retained],
                retain_sector_structure=retain_sector_structure,
                retain_sector_region=retain_sector_region,
                retain_ranges=[(hex(lo), hex(hi)) for lo, hi in retain_ranges],
                retained_nonzero_lanes=len(retained), rows=rows,
                all_16_exact=len(rows) == 16 and all(
                    r.get('same_physical_state') for r in rows))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('sensitivity', type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--retain-sector-structure', action='store_true')
    p.add_argument('--retain-sector-region', action='store_true')
    p.add_argument('--retain', action='append', default=[],
                   help='Additional hex byte range start:end')
    p.add_argument('--max-steps', type=int, default=16)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    ranges = [tuple(int(x, 16) for x in item.split(':'))
              for item in a.retain]
    result = audit(a.capture, a.sensitivity, a.retain_sector_structure,
                   a.retain_sector_region, ranges, a.max_steps)
    a.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(all_16_exact=result['all_16_exact'],
                          checked_steps=len(result['rows']))))
