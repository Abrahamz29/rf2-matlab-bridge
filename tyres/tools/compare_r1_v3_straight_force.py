"""Quantify prescribed straight-hub source force versus observed native motion."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct

from analyze_r1_linked_wear_motion import load


def compare(source_report: Path, capture: Path) -> dict:
    source_report, capture = Path(source_report), Path(capture)
    source = json.loads(source_report.read_text())
    manifest = json.loads((capture / 'manifest.json').read_text())
    if source['status'] != 'source_tgm_flat_scene_straight_hub' or \
            source['steps'] != manifest['motion']['runtime_steps'] or \
            source['tgm_sha256'] != manifest['target_tgm_sha256']:
        raise ValueError('Matching source/native R1 trajectory required')
    rows = []
    for step, predicted in enumerate(source['rows'], 1):
        native = load(capture, step, 'force_leave', manifest['runtime'],
                      manifest['thread'])[1]
        force = struct.unpack_from('<3d', native['runtime_header'], 0xe20)
        delta = tuple(a - b for a, b in zip(predicted['force'], force))
        rows.append(dict(step=step, source_force=predicted['force'],
                         native_force=force, delta_n=delta))
    return dict(status='straight_prescribed_hub_numerical_force_check',
                source_report=str(source_report), capture=str(capture),
                max_absolute_component_error_n=max(abs(x)
                    for row in rows for x in row['delta_n']), rows=rows,
                boundary='Source motion is generated straight from the operating '
                    'point; native tTool motion is an independent prescribed '
                    'boundary. Numerical comparison does not imply bitwise '
                    'identity of all physical state.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source_report', type=Path)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.source_report, a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(result['max_absolute_component_error_n'])
