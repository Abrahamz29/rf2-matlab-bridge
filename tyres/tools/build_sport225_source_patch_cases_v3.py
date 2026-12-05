"""Build PatchV1 R/D with separate structural sweep and TGM area profiles.

Every contact state comes from a verified source checkpoint. The structural
profile and controller ancestry remain explicitly native-seeded. Native raw
Patch packets are never read by this producer.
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
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from build_sport225_source_patch_volume import source_sample
from build_sport225_source_lookup_precursor import rim_volume_from_tgm
from capture_source_sport_case2_entry import sha
from solve_patch_contact_bounded import _records
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_native_crt_atan import load_atan_table
from tyres.reconstruction.qsa_native_crt_atan_small import atan2_observed
from tyres.reconstruction.qsa_native_crt_trig import sin_cos
from tyres.reconstruction.qsa_patch_case_producer import SolvedPatchTest, produce_patch_case, _raw_samples
from tyres.reconstruction.qsa_patch_structural_grid import prepare_patch_from_profiles
from tyres.reconstruction.qsa_patch_test_record import patch_test_summary
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.tgm_input import load_tgm

TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
GRID = ROOT / 'tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le'
PE = Path('C:/Program Files (x86)/Steam/steamapps/common/rFactor 2/Bin64/rFactor2 Mod Mode.exe')


def build(spec_path: Path, *, case: int, tgm_path: Path = TGM,
          grid_path: Path = GRID) -> tuple[dict, dict | None]:
    if type(case) is not int or case not in range(11):
        raise ValueError('Patch case 0..10 required')
    model = load_tgm(tgm_path).require_valid()
    geometry = geometry_from_tgm(model)
    nodes, sections, layers = len(geometry), 122, 2
    counts = tuple(len(model.axes[k]) for k in
                   ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    if counts != (1, 1, 1) or nodes != 49:
        raise ValueError('This producer is pinned to one-point Sport225')
    records, kind = _records(grid_path, counts=counts, nodes=nodes)
    if kind != 'outer_profiles_only':
        raise ValueError('Expected source profile-only structural grid')
    sweep = prepare_patch_from_profiles(records, axis_counts=counts, nodes=nodes,
                                        case=case, sections=sections,
                                        normal=(0.0, 1.0, 0.0))
    profile = sweep['outer_profile']
    reference_profile = tuple(tuple(g.outer[:2]) for g in geometry)
    spec = json.loads(spec_path.read_text())
    if spec.get('schema') != 1 or spec.get('kind') != 'sport225_source_patch_volume_input':
        raise ValueError('Explicit source Patch manifest required')
    entries = spec.get('entries', [])
    entries = [row for row in entries if row['case'] == case]
    if [row['test'] for row in entries] != list(range(len(entries))) or len(entries) > 10:
        raise ValueError('Ordered, consecutive selected-case tests 0..9 required')
    if spec.get('tgm_sha256') != model.sha256 or \
            spec.get('structural_grid_sha256') != sha(grid_path):
        raise ValueError('Manifest TGM/structural-profile identity differs')
    factors = tuple(_field(node, 'RingAndRim')[0] for node in model.nodes)
    inner, outer = tuple(g.inner for g in geometry), tuple(g.outer for g in geometry)
    rim_volume = rim_volume_from_tgm(model)
    table = load_atan_table(PE)
    tests, rows = [], []
    for row in entries:
        test = row['test']
        report_path = (ROOT / row['report']).resolve()
        checkpoint = report_path.with_suffix('.checkpoint')
        if not report_path.is_relative_to(ROOT) or \
                sha(report_path) != row['report_sha256'] or \
                sha(checkpoint / 'manifest.json') != row['checkpoint_manifest_sha256']:
            raise ValueError(f'Test{test} report/manifest hash differs')
        checked = source_sample(report_path, case=case, test=test, model=model,
                                inner_x=tuple(x[0] for x in inner),
                                rim_volume=rim_volume)
        allowed = {'source_native_seeded', 'native'}
        if checked['grid_sha256'] != sha(grid_path) or \
                checked['grid_origin'] != 'source_native_seeded' or \
                any(checked[k] not in allowed for k in
                    ('controls_origin', 'history_origin')):
            raise ValueError(f'Test{test} source lineage differs')
        with gzip.open(checkpoint / 'state.json.gz', 'rt') as stream:
            state = json.load(stream)
        control = json.loads((checkpoint / 'control.json').read_text())
        positions, masses, loads = state['positions'], state['masses'], control['contact']
        plane = sweep['plane_heights_m'][test]
        if state['plane_offset'] != plane:
            raise ValueError(f'Test{test} plane height differs from source sweep')
        summary = patch_test_summary(
            positions=positions, masses=masses, contact_loads=loads,
            profile_factors=factors, inner_geometry=inner, outer_geometry=outer,
            section_count=sections, layer_count=layers,
            pressure_pa=model.axes['GaugePressure'][0] + 101325.0,
            outer_pressure_pa=101325.0,
            carcass_temperature_k=model.axes['CarcassTemperature'][0],
            angular_speed_rad_s=model.axes['RotationSquared'][0] ** .5,
            rim_volume_m3=rim_volume, completed=True,
            atan2_fn=lambda y, x: atan2_observed(y, x, table), sin_cos_fn=sin_cos)
        header = list(summary.header_first16)
        if case >= 7:
            patch_force = state.get('patch_force')
            if (not isinstance(patch_force, (list, tuple)) or len(patch_force) != 2 or
                    state.get('target_x', 0.0) != 0.0 or
                    state.get('target_z', 0.0) != 0.0 or
                    not isinstance(control.get('contact'), list)):
                raise ValueError('Case7..10 source patch-force state required')
            axis = 0 if case in (7, 8) else 1
            other = 1 - axis
            sign = -1 if case in (7, 9) else 1
            if patch_force[axis] * sign <= 0.0 or patch_force[other] != 0.0:
                raise ValueError('Source Patch case tangential force direction differs')
            # 99f260.c:648-664 copies QSA+b8/c0 into header7/8 when
            # explicit X/Z targets (+98/+a0) are zero. V4 Patch entries
            # prescribe only the tangential patch force; target X/Z=0.
            header[7:9] = patch_force
        # Parentheses keep native section/layer/node indexing explicit.
        solved = tuple(tuple(tuple(positions[((((sections - 6 + c) % sections) * layers + 1) * nodes + n)])
                             for c in range(13)) for n in range(nodes))
        contact = tuple(tuple(loads[((((sections - 6 + c) % sections) * layers + 1) * nodes + n)]
                              for c in range(13)) for n in range(nodes))
        tests.append(SolvedPatchTest(
            prepared_coordinate=sweep['prepared_penetrations_m'][test],
            solved_positions=solved, contact_loads=contact,
            plane_height=plane, plane_normal=(0.0, 1.0, 0.0),
            header_first16=tuple(header),
            load_volume=summary.load_volume, completed=True))
        rows.append(dict(test=test, steps=checked['steps'],
                         residual_n=checked['residual_n'],
                         report_sha256=checked['report_sha256'],
                         checkpoint_manifest_sha256=checked['checkpoint_manifest_sha256'],
                         input_origins={key: checked[key] for key in
                                        ('grid_origin', 'controls_origin', 'history_origin')},
                         header_first16=header,
                         load_volume=list(summary.load_volume),
                         plane_height_m=plane,
                         prepared_coordinate_shape=[nodes, 13],
                         solved_outer_shape=[nodes, 13, 3],
                         contact_load_shape=[nodes, 13]))
    report = dict(schema=3, kind='sport225_source_patch_case', case=case,
                  source_only=False, input_origin='source_native_seeded',
                  source_scope='converged source contact states; native-seeded structural grid and controller ancestry',
                  manifest_sha256=sha(spec_path), tgm_sha256=model.sha256,
                  structural_grid_sha256=sha(grid_path),
                  structural_grid_kind=kind, source_producer_sha256=sha(Path(__file__)),
                  crt_executable_sha256=sha(PE),
                  test_records=rows, completed_tests=len(tests),
                  missing_tests=list(range(len(tests), 10)),
                  profile_outer_xy_m=profile,
                  load_density_reference_profile_xy_m=reference_profile,
                  load_density_reference_origin='TGM original outer geometry; QSA+0x100',
                  plane_heights_m=sweep['plane_heights_m'],
                  deflection_step_m=sweep['nominal_deflection_step_m'],
                  complete=len(tests) == 10)
    raw = tuple(_raw_samples(test, nodes) for test in tests)
    raw_bytes = struct.pack('<' + str(len(tests)*nodes*13*4) + 'd',
                            *(v for test in raw for node in test for circ in node for v in circ))
    report['raw_record_shape'] = [len(tests), nodes, 13, 4]
    report['raw_record_sha256'] = hashlib.sha256(raw_bytes).hexdigest()
    if len(tests) != 10:
        _bind_loaded_sources(report)
        return report, {'raw': raw_bytes}
    produced = produce_patch_case(tests, reference_profile, sections=sections,
                                  deflection_step=sweep['nominal_deflection_step_m'])
    r_bytes = struct.pack('<16d', *produced['patch_r16'])
    d_bytes = struct.pack(f"<{len(produced['patch_d13_f32'])}f", *produced['patch_d13_f32'])
    report.update(patch_r16=list(produced['patch_r16']),
                  patch_r_sha256=hashlib.sha256(r_bytes).hexdigest(),
                  patch_d_shape=[nodes, 12, 13],
                  patch_d_sha256=hashlib.sha256(d_bytes).hexdigest(),
                  volume_fit_status=produced['volume_fit_status'],
                  center_pair_indices=produced['center_pair_indices'])
    processed_bytes = struct.pack('<' + str(10*nodes*13*4) + 'd',
                                  *(v for test in produced['processed_records']
                                    for node in test for circ in node for v in circ))
    report['processed_record_shape'] = [10, nodes, 13, 4]
    report['processed_record_sha256'] = hashlib.sha256(processed_bytes).hexdigest()
    _bind_loaded_sources(report)
    return report, {'raw': raw_bytes, 'r': r_bytes, 'd': d_bytes,
                    'processed': processed_bytes}


def _bind_loaded_sources(report: dict) -> None:
    loaded = {path.relative_to(ROOT).as_posix(): sha(path)
              for module in tuple(sys.modules.values())
              if (value := getattr(module, '__file__', None)) and
              (path := Path(value).resolve()).suffix == '.py' and
              path.is_relative_to(ROOT)}
    report['loaded_local_source_sha256'] = dict(sorted(loaded.items()))
    report['loaded_local_source_digest'] = hashlib.sha256(
        json.dumps(report['loaded_local_source_sha256'], sort_keys=True,
                   separators=(',', ':')).encode()).hexdigest()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--case', type=int, required=True)
    p.add_argument('--tgm', type=Path, default=TGM)
    p.add_argument('--grid', type=Path, default=GRID)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh output folder')
    report, payload = build(a.input, case=a.case,
                            tgm_path=a.tgm, grid_path=a.grid)
    a.out.mkdir(parents=True)
    if payload is not None:
        (a.out / 'raw-source-records.f64le').write_bytes(payload['raw'])
    if report['complete']:
        (a.out / 'patch-r16.f64le').write_bytes(payload['r'])
        (a.out / 'patch-d49x12x13.f32le').write_bytes(payload['d'])
        (a.out / 'processed-10x49x13x4.f64le').write_bytes(payload['processed'])
    (a.out / 'report.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'completed_tests': report['completed_tests'],
                      'complete': report['complete'],
                      'missing_tests': report['missing_tests']}))


if __name__ == '__main__':
    main()
