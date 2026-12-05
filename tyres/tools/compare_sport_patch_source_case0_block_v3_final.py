"""Compare a completed Block V3 Case0 test to retained native raw data.

Only thirteen captured outer sections and their contact loads are available.
The native test's exact solver step count was not captured in this packet.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass

SECTIONS = 122
NODES = 49
LAYERS = 2


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _spans(meta: dict, raw: bytes) -> dict[str, bytes]:
    return {row['label']: raw[row['offset']:row['offset'] + row['size']]
            for row in meta['ranges']}


def _stats(source: list[float], native: list[float]) -> dict:
    if len(source) != len(native):
        raise ValueError('Compared vectors differ in length')
    mismatches = [(i, s, n) for i, (s, n) in enumerate(zip(source, native))
                  if struct.pack('<d', s) != struct.pack('<d', n)]
    return {'exact': len(source) - len(mismatches), 'total': len(source),
            'max_absolute_error': max((abs(s - n) for _, s, n in mismatches),
                                      default=0.0),
            'mean_absolute_error': sum(abs(s - n) for _, s, n in mismatches) /
                                   len(source),
            'first_mismatch': mismatches[0] if mismatches else None}


def compare(report_path: Path, checkpoint: Path, native_dir: Path, *, test: int) -> dict:
    if type(test) is not int or test not in range(10):
        raise ValueError('Case0 test index 0..9 required')
    native_test = test + 5
    report = json.loads(report_path.read_text())
    if (report['case'], report['test'], report['complete'], report['stopped']) != (
            0, test, True, 'converged_block') or report['backend'] != 'fast_block_v3':
        raise ValueError('Completed Block V3 source Case0 test required')
    manifest = json.loads((checkpoint / 'manifest.json').read_text())
    if manifest['provenance'] != report['provenance']:
        raise ValueError('Checkpoint/report provenance differs')
    provenance = report['provenance']
    if (any(_sha(ROOT / name) != digest
            for name, digest in provenance['source_files'].items()) or
            any(_sha(ROOT / 'tyres/output/reconstruction/native' / name) != digest
                for name, digest in provenance['binary_sha256'].items())):
        raise ValueError('Block V3 source/binary identity differs')
    state_path = checkpoint / 'state.json.gz'
    control_path = checkpoint / 'control.json'
    if (_sha(state_path), _sha(control_path)) != (
            manifest['state_sha256'], manifest['control_sha256']):
        raise ValueError('Source checkpoint payload digest differs')
    with gzip.open(state_path, 'rt') as stream:
        state = json.load(stream)
    control = json.loads(control_path.read_text())
    if state['step_counter'] + 1 != report['steps'] or control['steps'] != report['steps']:
        raise ValueError('Checkpoint/report step differs')
    if len(state['positions']) != SECTIONS * LAYERS * NODES or len(control['contact']) != len(state['positions']):
        raise ValueError('Expected full Sport225 source mesh and contact')
    metric = completion_metric(state['forces'], total_mass=native_total_mass(state['masses']),
                               full_state_count=len(state['positions']), axisymmetric=False)
    if (not metric.complete or metric.combined_error != report['combined_error_n'] or
            metric.threshold != report['threshold_n']):
        raise ValueError('Source report convergence metric differs')
    native_meta_path = native_dir / f'test-{native_test}-ranges.json'
    native_raw_path = native_dir / f'test-{native_test}.bin'
    meta = json.loads(native_meta_path.read_text())
    raw = native_raw_path.read_bytes()
    if (meta['test_id'], meta['case_index'], meta['sha256']) != (
            native_test, 0, hashlib.sha256(raw).hexdigest()):
        raise ValueError('Native raw test identity/hash differs')
    native_manifest = json.loads((native_dir / 'manifest.json').read_text())
    if native_manifest['tgm_sha256'] != report['provenance']['tgm_sha256']:
        raise ValueError('Native/source TGM identity differs')
    spans = _spans(meta, raw)
    qsa = spans['post_qsa_controls']
    plane = struct.unpack_from('<d', qsa, 0x58)[0]
    source_plane = state['plane_offset']
    normal = struct.unpack_from('<3d', qsa, 0x40)
    if normal != (0.0, 1.0, 0.0):
        raise ValueError('This source Patch test uses the Y-up contact plane')
    native_samples = struct.unpack('<' + str(NODES * 13 * 4) + 'd',
                                   spans['post_record_samples'])
    source_position = [[], [], []]
    native_position = [[], [], []]
    source_load, native_load = [], []
    source_depth, native_depth = [], []
    source_positive = native_positive = 0
    for circ in range(13):
        section = (SECTIONS - 6 + circ) % SECTIONS
        record = spans[f'post_outer_section_{circ}']
        for node in range(NODES):
            index = (section * LAYERS + 1) * NODES + node
            xyz = state['positions'][index]
            actual_xyz = struct.unpack_from('<3d', record, node * 0xb0 + 0x30)
            for axis in range(3):
                source_position[axis].append(xyz[axis])
                native_position[axis].append(actual_xyz[axis])
            load = control['contact'][index]
            actual_load = struct.unpack_from('<d', record, node * 0xb0 + 0x90)[0]
            source_load.append(load)
            native_load.append(actual_load)
            source_positive += load > 0.0
            native_positive += actual_load > 0.0
            depth = source_plane - ((xyz[1] * normal[1] + normal[0] * xyz[0]) +
                             xyz[2] * normal[2])
            sample_index = (node * 13 + circ) * 4
            source_depth.append(depth)
            native_depth.append(native_samples[sample_index + 1])
    return {'source_report': str(report_path), 'source_checkpoint': str(checkpoint),
            'native_raw': str(native_raw_path),
            'source_report_sha256': _sha(report_path),
            'source_checkpoint_manifest_sha256': _sha(checkpoint / 'manifest.json'),
            'native_raw_sha256': _sha(native_raw_path),
            'source_steps': report['steps'],
            'source_residual_n': report['combined_error_n'],
            'native_test_step_count': 'not captured',
            'source_only': report['source_only'],
            'plane_offset_m': {'source': source_plane, 'native': plane,
                               'difference': source_plane - plane},
            'positions_m': {name: _stats(source_position[axis], native_position[axis])
                            for axis, name in enumerate(('x', 'y', 'z'))},
            'normal_contact_n': _stats(source_load, native_load),
            'penetration_m': _stats(source_depth, native_depth),
            'positive_contact_nodes': {'source': source_positive,
                                       'native': native_positive},
            'scope': 'Only thirteen outer sections; independent native final step count and full mesh were not captured.'}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--native-dir', type=Path, required=True)
    parser.add_argument('--test', type=int, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output path required')
    result = compare(args.report, args.checkpoint, args.native_dir, test=args.test)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'source_steps': result['source_steps'],
                      'max_position_error_m': max(row['max_absolute_error']
                                                  for row in result['positions_m'].values()),
                      'max_contact_error_n': result['normal_contact_n']['max_absolute_error']}))


if __name__ == '__main__':
    main()
