"""Compare a source-only straight-hub V4 run with warm native outputs.

This never feeds a native hub pose or native state back into the source run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from compare_r1_v3_warm256 import load


def compare(source_path: Path, capture: Path) -> dict:
    source_path, capture = Path(source_path), Path(capture)
    source = json.loads(source_path.read_text())
    manifest = json.loads((capture / 'manifest.json').read_text())
    if (source['status'] != 'post_native_v4_source_only_straight_hub' or
            source['steps'] != 256 or len(source['rows']) != 256 or
            source['native_step_outputs_read'] or
            manifest['motion']['runtime_steps'] != 256 or
            source['tgm_sha256'] != manifest['target_tgm_sha256']):
        raise ValueError('Complete source-only and native256 trajectories required')
    if len(source['source_sha256']) != source['source_module_count']:
        raise ValueError('Incomplete V4 source manifest')
    for name, digest in source['source_sha256'].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f'V4 source changed after straight run: {name}')
    runtime, thread = manifest['runtime'], manifest['thread']
    rows = []
    for step, src in enumerate(source['rows'], 1):
        _, native = load(capture, step, 'force_leave', runtime, thread)
        header = native['runtime_header']
        force = struct.unpack_from('<3d', header, 0xe20)
        torque = struct.unpack_from('<3d', header, 0xf38)
        rows.append(dict(step=step,
                         force_error_n=math.dist(src['force'], force),
                         torque_error_nm=math.dist(src['torque'], torque)))
    return dict(status='post_native_v4_straight_hub_output_comparison',
                source=str(source_path), capture=str(capture), steps=256,
                max_force_error_n=max(r['force_error_n'] for r in rows),
                max_torque_error_nm=max(r['torque_error_nm'] for r in rows),
                first_force_error_n=rows[0]['force_error_n'],
                first_torque_error_nm=rows[0]['torque_error_nm'],
                rows=rows,
                boundary='Source straight hub is prescribed without native data; '
                    'native force/torque are comparison outputs only. Native tTool '
                    'hub orientation can differ by roundoff from straight source.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.source, a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
        ('max_force_error_n', 'max_torque_error_nm')}))
