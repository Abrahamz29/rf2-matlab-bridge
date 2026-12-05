"""Audit completed fast source Patch Test1 against native raw record header."""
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

from tyres.reconstruction.qsa_geometry import geometry_from_tgm  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass  # noqa: E402
from tyres.reconstruction.qsa_native_crt_atan import load_atan_table  # noqa: E402
from tyres.reconstruction.qsa_native_crt_atan_small import atan2_observed  # noqa: E402
from tyres.reconstruction.qsa_native_crt_trig import sin_cos  # noqa: E402
from tyres.reconstruction.qsa_patch_test_record import patch_test_summary  # noqa: E402
from tyres.reconstruction.qsa_preparation import _field  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402

TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
CHECKPOINT = ROOT / 'tyres/output/reconstruction/sport225-patch-case0-test1-fast-seg17-20261205.checkpoint'
REPORT = ROOT / 'tyres/output/reconstruction/sport225-patch-case0-test1-fast-seg17-20261205.json'
PE = Path('C:/Program Files (x86)/Steam/steamapps/common/rFactor 2/Bin64/rFactor2 Mod Mode.exe')
NATIVE = ROOT / 'tyres/output/reconstruction/sport225-patch-raw-20261130-18132'


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output path required')
    model = load_tgm(TGM).require_valid()
    geometry = geometry_from_tgm(model)
    report = json.loads(REPORT.read_text())
    manifest = json.loads((CHECKPOINT / 'manifest.json').read_text())
    if (report['case'], report['test'], report['complete'], report['stopped']) != (
            0, 1, True, 'converged_block') or \
            report['steps'] % 100 != 0 or \
            report['provenance']['tgm_sha256'] != model.sha256 or \
            manifest['provenance'] != report['provenance']:
        raise ValueError('Completed source report/checkpoint identity differs')
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    if (digest(CHECKPOINT / 'state.json.gz'), digest(CHECKPOINT / 'control.json')) != (
            manifest['state_sha256'], manifest['control_sha256']):
        raise ValueError('Source checkpoint payload digest differs')
    with gzip.open(CHECKPOINT / 'state.json.gz', 'rt') as stream:
        state = json.load(stream)
    control = json.loads((CHECKPOINT / 'control.json').read_text())
    if state['step_counter'] + 1 != report['steps'] or control['steps'] != report['steps']:
        raise ValueError('Source checkpoint/report step differs')
    metric = completion_metric(state['forces'],
                               total_mass=native_total_mass(state['masses']),
                               full_state_count=len(state['positions']),
                               axisymmetric=False)
    if (not metric.complete or metric.combined_error != report['combined_error_n'] or
            metric.threshold != report['threshold_n']):
        raise ValueError('Source checkpoint convergence metric differs')
    factors = tuple(_field(node, 'RingAndRim')[0] for node in model.nodes)
    inner = tuple(node.inner for node in geometry)
    outer = tuple(node.outer for node in geometry)
    table = load_atan_table(PE)
    source = patch_test_summary(
        positions=state['positions'], masses=state['masses'],
        contact_loads=control['contact'], profile_factors=factors,
        inner_geometry=inner, outer_geometry=outer,
        section_count=122, layer_count=2,
        pressure_pa=335425.0, outer_pressure_pa=101325.0,
        carcass_temperature_k=353.15, angular_speed_rad_s=0.0,
        rim_volume_m3=0.01817, completed=True,
        atan2_fn=lambda y, x: atan2_observed(y, x, table),
        sin_cos_fn=sin_cos)
    meta = json.loads((NATIVE / 'test-6-ranges.json').read_text())
    raw = (NATIVE / 'test-6.bin').read_bytes()
    native_manifest = json.loads((NATIVE / 'manifest.json').read_text())
    if (meta['test_id'], meta['case_index'], meta['sha256']) != (
            6, 0, hashlib.sha256(raw).hexdigest()) or \
            native_manifest['tgm_sha256'] != model.sha256:
        raise ValueError('Native raw test/TGM identity differs')
    row = next(item for item in meta['ranges']
               if item['label'] == 'post_record_header')
    native = struct.unpack_from('<23d', raw, row['offset'])
    comparisons = []
    for index, (value, actual) in enumerate(zip(source.header_first16, native[:16])):
        comparisons.append({'index': index, 'source': value, 'native': actual,
                            'exact': struct.pack('<d', value) == struct.pack('<d', actual),
                            'absolute_error': abs(value - actual)})
    report = {'source_header_first16': source.header_first16,
              'native_header_first16': native[:16],
              'fields': comparisons,
              'exact_fields': sum(row['exact'] for row in comparisons),
              'max_header_absolute_error': max(row['absolute_error'] for row in comparisons),
              'source_load_volume': source.load_volume,
              'native_load_volume': (native[17], native[18]),
              'load_error_n': source.load_volume[0] - native[17],
              'volume_error_m3': source.load_volume[1] - native[18],
              'source_rotation': source.rotation,
              'source_only': False,
              'scope': 'Completed native-seeded source contact state versus a separate native final raw test; native exact step count and full mesh unavailable.'}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: report[key] for key in ('exact_fields',
                                                'max_header_absolute_error',
                                                'load_error_n',
                                                'volume_error_m3')}))


if __name__ == '__main__':
    main()
