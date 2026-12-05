"""Export all eleven Patch cases after 110 actual native-order source tests.

Only the pure transport writer is reused from the earlier diagnostic tool.
The final provenance boundary requires every case's own ten integrations;
equivalence-derived data is not admitted. No native result is read.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from build_sport225_patch_warm_all_actual_v8_manifest import validate_manifest
from capture_source_sport_case2_entry import sha
from sport225_diagnostic_transport_v1 import write_bundle
from tgm_container_writer import PATCH_NAMES, PatchCase
from tyres.reconstruction.tgm_input import load_tgm

POLICY = 'native_patch_position_cache_v1'
KIND = 'sport225_source_actual_export_input'
TRANSPORT = 'tyres/tools/sport225_diagnostic_transport_v1.py'


def _path(value: str | Path) -> Path:
    result = (ROOT / value).resolve()
    if not result.is_relative_to(ROOT):
        raise ValueError('Actual source export path outside retained workspace')
    return result


def _json(path: Path, digest: str) -> dict:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f'Source JSON identity differs: {path}')
    return json.loads(raw)


def _sources(report: dict) -> None:
    for name, digest in report['loaded_local_source_sha256'].items():
        if sha(_path(name)) != digest:
            raise ValueError(f'Source producer changed: {name}')


def build(spec_path: Path, out: Path) -> dict:
    spec_path, out = _path(spec_path), _path(out)
    spec_raw = spec_path.read_bytes()
    spec = json.loads(spec_raw)
    if (spec.get('schema'), spec.get('kind')) != (1, KIND):
        raise ValueError('Explicit actual-110 export specification required')
    if out.exists():
        raise FileExistsError('Fresh actual diagnostic output required')
    tgm = _path(spec['tgm'])
    model = load_tgm(tgm).require_valid()
    if (model.sha256 != spec['tgm_sha256'] or len(model.nodes) != 49 or
            any(len(model.axes[key]) != 1 for key in
                ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))):
        raise ValueError('Pinned one-point Sport225 authoring input required')
    actual_path = _path(spec['actual_manifest'])
    if sha(actual_path) != spec['actual_manifest_sha256']:
        raise ValueError('Actual-110 manifest identity differs')
    actual = validate_manifest(actual_path, required_cases=range(11))
    if (actual.get('actual_integrated_fit_tests') != 110 or
            actual.get('derived_cases') != [] or
            actual.get('initial_position_policy') != POLICY or
            actual.get('tgm_sha256') != model.sha256 or
            [(row['case'], row['test']) for row in actual['entries']] !=
                [(case, test) for case in range(11) for test in range(10)]):
        raise ValueError('All 110 actual source fits without substitutions required')
    lookup_dir = _path(spec['lookup']['folder'])
    lookup_report = _json(lookup_dir / 'report.json', spec['lookup']['report_sha256'])
    if (lookup_report.get('kind') != 'sport225_source_lookup_warm_actual_v5' or
            lookup_report.get('schema') != 5 or
            lookup_report.get('complete_diagnostic_record') is not True or
            lookup_report.get('suitable_for_runtime') is not False or
            lookup_report.get('actual_integrated_contact_tests') != 70 or
            lookup_report.get('total_actual_integrated_fit_tests') != 110 or
            lookup_report.get('derived_case_indices') != [] or
            lookup_report.get('initial_position_policy') != POLICY or
            lookup_report.get('full_actual_manifest_sha256') != sha(actual_path) or
            _path(lookup_report['full_actual_manifest']) != actual_path or
            lookup_report.get('tgm_sha256') != model.sha256 or
            lookup_report.get('structural_grid_sha256') != actual['structural_grid_sha256']):
        raise ValueError('Final actual-70 Lookup and actual-110 dataset must agree')
    _sources(lookup_report)
    lookup = (lookup_dir / 'lookup-record220.f64le').read_bytes()
    if hashlib.sha256(lookup).hexdigest() != lookup_report['record_sha256']:
        raise ValueError('Actual source Lookup payload differs')
    rows = spec['cases']
    if (any(type(row['case']) is not int for row in rows) or
            [row['case'] for row in rows] != list(range(11))):
        raise ValueError('Eleven ordered actual source Patch cases required')
    cases, lineage, spacing = [], [], set()
    proof_keys = ('test', 'report_sha256', 'checkpoint_manifest_sha256',
                  'entry_manifest_sha256', 'selected_positions_sha256', 'position_branch')
    for row in rows:
        case, folder = row['case'], _path(row['folder'])
        report = _json(folder / 'report.json', row['report_sha256'])
        legacy = case == 0
        expected_kind = ('sport225_source_patch_case_warm_v7' if case <= 1 else
                         'sport225_source_patch_case_warm_actual_v8')
        producer = ('tyres/tools/wrap_sport225_patch_warm_rd_v7.py' if case <= 1 else
                    'tyres/tools/wrap_sport225_patch_warm_actual_v8.py')
        if (report.get('kind') != expected_kind or report.get('case') != case or
                report.get('complete') is not True or report.get('completed_tests') != 10 or
                report.get('actual_source_integrations') != 10 or
                report.get('warm_v7_actual_tests') != (9 if legacy else 10) or
                report.get('source_only') is not False or
                report.get('input_origin') != 'source_native_seeded' or
                report.get('initial_position_policy') != POLICY or
                report.get('wrapper_producer_sha256') != sha(ROOT / producer) or
                report.get('tgm_sha256') != model.sha256 or
                report.get('structural_grid_sha256') != actual['structural_grid_sha256']):
            raise ValueError(f'Case{case} requires its actual warm ten-test wrapper')
        _sources(report)
        base_dir = _path(report['source_rd_dir'])
        base = _json(base_dir / 'report.json', report['source_rd_report_sha256'])
        input_path = _path(report['manifest_path'])
        input_manifest = _json(input_path, report['manifest_sha256'])
        expected_rows = [item for item in actual['entries'] if item['case'] == case]
        row_pairs = [(item['report_sha256'], item['checkpoint_manifest_sha256'])
                     for item in expected_rows]
        if (base.get('kind') != 'sport225_source_patch_case' or
                base.get('schema') != 3 or base.get('case') != case or
                base.get('complete') is not True or base.get('completed_tests') != 10 or
                base.get('manifest_sha256') != sha(input_path) or
                base.get('source_producer_sha256') != sha(ROOT /
                    'tyres/tools/build_sport225_source_patch_cases_v3.py') or
                [(item['report_sha256'], item['checkpoint_manifest_sha256'])
                 for item in base['test_records']] != row_pairs or
                [(item['report_sha256'], item['checkpoint_manifest_sha256'])
                 for item in input_manifest['entries'] if item['case'] == case] != row_pairs):
            raise ValueError('Stored R/D inputs differ from actual-110 test records')
        observed = actual['inventory'][str(case)]['observed_rows']
        expected_proof = [{key: item[key] for key in proof_keys}
                          for item in observed if not (legacy and item['test'] == 0)]
        if report.get('test_proof') != expected_proof:
            raise ValueError('Actual wrapper position/entry proof differs')
        payloads = []
        for filename, key in (('patch-r16.f64le', 'patch_r_sha256'),
                              ('patch-d49x12x13.f32le', 'patch_d_sha256')):
            data = (folder / filename).read_bytes()
            if (hashlib.sha256(data).hexdigest() != report[key] or
                    report[key] != base[key] or data != (base_dir / filename).read_bytes()):
                raise ValueError('Actual R/D payload or base bytes differ')
            payloads.append(data)
        if report['deflection_step_m'] != base['deflection_step_m']:
            raise ValueError('Wrapper/base deflection spacing differs')
        spacing.add(report['deflection_step_m'])
        cases.append(PatchCase(PATCH_NAMES[case], *payloads))
        lineage.append(dict(case=case, origin='source_integrated_warm_actual',
            report_sha256=sha(folder / 'report.json'), initial_position_policy=POLICY,
            actual_integrations=10, legacy_actual_tests=1 if legacy else 0))
    if len(spacing) != 1 or sha(tgm) != model.sha256:
        raise ValueError('Shared spacing and unchanged authoring input required')
    result = write_bundle(out, base_text=tgm.read_text(), lookup=lookup, cases=cases,
        deflection_step=next(iter(spacing)), fixture_only=False,
        lineage=dict(input_spec_path=str(spec_path),
            input_sha256=hashlib.sha256(spec_raw).hexdigest(), tgm_sha256=model.sha256,
            full_actual_manifest=str(actual_path), full_actual_manifest_sha256=sha(actual_path),
            case_lineage=lineage, integrated_cases=list(range(11)), derived_cases=[],
            actual_integrated_fit_tests=110, separate_case2_test0_crosschecks=0,
            source_lookup_folder=str(lookup_dir),
            source_lookup_report_sha256=sha(lookup_dir / 'report.json'),
            provenance_scope='110 actual source integrations; no equivalence-derived case or extra counted crosscheck'))
    result.update(exporter_sha256=sha(Path(__file__)), all_110_actual_tests_complete=True,
                  transport_serializer_sha256=sha(ROOT / TRANSPORT))
    result['loaded_local_source_sha256'].update({
        TRANSPORT: sha(ROOT / TRANSPORT),
        'tyres/tools/export_sport225_actual_diagnostic_bundle.py': sha(Path(__file__)),
        'tyres/tools/build_sport225_patch_warm_all_actual_v8_manifest.py':
            sha(ROOT / 'tyres/tools/build_sport225_patch_warm_all_actual_v8_manifest.py')})
    (out / 'manifest.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    result = build(a.input, a.out)
    print(json.dumps({key: result[key] for key in
        ('source_cases_complete', 'all_110_actual_tests_complete', 'diagnostic_only', 'suitable_for_runtime')}))


if __name__ == '__main__':
    main()
