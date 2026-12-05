"""Counterfactual heldout audit using one pre-existing setup control lane."""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import struct

import compare_r1_heldout16 as heldout
from analyze_r1_linked_wear_motion import load


def audit(prediction: Path, capture: Path) -> dict:
    frozen = json.loads(Path(prediction).read_text())
    old = Path(frozen['setup'])
    manifest = json.loads((old / 'manifest.json').read_text())
    old_header = load(old, 1, 'runtime_enter', manifest['runtime'],
                      manifest['thread'])[1]['runtime_header']
    offset = 0x1238
    old_value = old_header[offset:offset + 8]
    original = heldout.from_capture_setup

    def patched_setup(folder, *, scenario):
        scene, state = original(folder, scenario=scenario)
        header = bytearray(state.header)
        if header[offset:offset + 8] != bytes(8):
            raise ValueError('Expected frozen sparse-header omission')
        header[offset:offset + 8] = old_value
        return scene, replace(state, header=bytes(header))

    try:
        heldout.from_capture_setup = patched_setup
        report = heldout.compare(prediction, capture)
    finally:
        heldout.from_capture_setup = original
    report.update(counterfactual=True,
                  old_setup_lane_offset=hex(offset),
                  old_setup_lane_bytes=old_value.hex(),
                  old_setup_lane_double=struct.unpack('<d', old_value)[0],
                  origin='Same TGM prior 50%-slip setup, captured before heldout; '
                         'omitted from original sparse header because its '
                         'positive patch branch was inactive there.')
    return report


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
    print(json.dumps(dict(old_lane=result['old_setup_lane_double'],
                          exact_steps=result['exact_physical_steps'])))
