"""Posthoc comparison of the actual-110 diagnostic bundle and native data.

This observer consumes the final exported arrays. It never feeds native
values back into the source solve or data producer.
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
sys.path.insert(0, str(ROOT))
from tyres.tools.capture_source_sport_case2_entry import sha

FINAL = ROOT / 'tyres/output/reconstruction/sport225-final-idle-lookup-patch-20261205-run1'
NAMES = ['MID', 'LGP', 'HGP', 'LCT', 'HCT', 'LRS', 'HRS', 'NFX', 'PFX', 'NFZ', 'PFZ']


def _read(path: Path, digest: str, size: int) -> bytes:
    raw = path.read_bytes()
    if len(raw) != size or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f'Raw data identity/length differs: {path}')
    return raw


def _workspace_path(value: str) -> Path:
    path = (ROOT / value).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('Source provenance outside retained workspace')
    return path


def _container(tgm_path: Path, raw: dict[str, bytes]) -> dict:
    """Independently inspect the written TGM and bind its CRCs to raw arrays."""
    from tyres.tools.tgm_container_schema import inspect, patch_checksum
    result = inspect(tgm_path)
    lookup = result['lookup']
    if (lookup.get('format') != 'LookupV2' or lookup.get('nodes') != 49 or
            lookup.get('grid_points') != 1 or
            lookup.get('length_matches') is not True or
            lookup.get('checksum_matches') is not True or
            len(lookup.get('records', [])) != 1 or
            [row['name'] for row in result['patch_cases']] != NAMES):
        raise ValueError('Written diagnostic TGM shape/checksum differs')
    record = lookup['records'][0]
    words = record['header_f64'] + [v for node in record['node_f64x4'] for v in node]
    if struct.pack('<220d', *words) != raw['lookup']:
        raise ValueError('Written TGM Lookup/NaN bits differ from raw arrays')
    cases = []
    for case, row in enumerate(result['patch_cases']):
        r = raw['patch_r'][case*128:(case+1)*128]
        d = raw['patch_d'][case*30576:(case+1)*30576]
        if (row.get('r_bytes') != 128 or row.get('d_words') != 7644 or
                row.get('d_length_matches') is not True or
                row.get('checksum_matches') is not True or
                struct.pack('<16d', *row['r_f64']) != r or
                row['r_checksum_computed'] != patch_checksum(r) or
                row['d_checksum_computed'] != patch_checksum(d)):
            raise ValueError('Written TGM Patch case differs from raw arrays')
        cases.append(dict(case=case, name=row['name'], crc_matches=True,
                          r_bytes=128, d_words=7644))
    return dict(tgm_sha256=sha(tgm_path), independent_reader=True,
        lookup_payload_exact=True, lookup_crc_matches=True,
        patch_cases=cases, all_patch_crcs_match_raw_arrays=True)


def _source_lineage(meta: dict, raw: dict[str, bytes]) -> None:
    """Bind arrays to retained inputs and the 110 genuine test completions."""
    origin = meta['data_origin']
    spec_path = _workspace_path(origin['input_spec_path'])
    if (sha(spec_path) != origin['input_sha256'] or
            meta.get('exporter_sha256') != sha(ROOT /
                'tyres/tools/export_sport225_actual_diagnostic_bundle.py') or
            meta.get('transport_serializer_sha256') != sha(ROOT /
                'tyres/tools/sport225_diagnostic_transport_v1.py')):
        raise ValueError('Source export input/producer identity differs')
    spec = json.loads(spec_path.read_text())
    if (spec.get('kind') != 'sport225_source_actual_export_input' or
            spec.get('tgm_sha256') != origin['tgm_sha256'] or
            [row['case'] for row in spec['cases']] != list(range(11))):
        raise ValueError('Complete ordered source export input required')
    from tyres.tools.build_sport225_patch_warm_all_actual_v8_manifest import validate_manifest
    actual_path = _workspace_path(spec['actual_manifest'])
    if (sha(actual_path) != spec['actual_manifest_sha256'] or
            sha(actual_path) != origin['full_actual_manifest_sha256'] or
            _workspace_path(origin['full_actual_manifest']) != actual_path):
        raise ValueError('Actual source run manifest identity differs')
    actual = validate_manifest(actual_path, required_cases=range(11))
    if (actual.get('actual_integrated_fit_tests') != 110 or
            actual.get('derived_cases') != [] or
            actual.get('tgm_sha256') != origin['tgm_sha256'] or
            sha(_workspace_path(spec['tgm'])) != origin['tgm_sha256']):
        raise ValueError('All 110 actual source fits required')
    for name, digest in meta['loaded_local_source_sha256'].items():
        if sha(_workspace_path(name)) != digest:
            raise ValueError('Bundle producer source changed')
    lookup = _workspace_path(spec['lookup']['folder'])
    if (sha(lookup / 'report.json') != spec['lookup']['report_sha256'] or
            sha(lookup / 'report.json') != origin['source_lookup_report_sha256'] or
            (lookup / 'lookup-record220.f64le').read_bytes() != raw['lookup']):
        raise ValueError('Exported Lookup is not the retained source record')
    lookup_report = json.loads((lookup / 'report.json').read_text())
    if (lookup_report.get('kind') != 'sport225_source_lookup_warm_actual_v5' or
            lookup_report.get('schema') != 5 or
            lookup_report.get('complete_diagnostic_record') is not True or
            lookup_report.get('record_sha256') != hashlib.sha256(raw['lookup']).hexdigest() or
            lookup_report.get('tgm_sha256') != origin['tgm_sha256'] or
            lookup_report.get('structural_grid_sha256') != actual['structural_grid_sha256'] or
            lookup_report.get('actual_integrated_contact_tests') != 70 or
            lookup_report.get('total_actual_integrated_fit_tests') != 110 or
            lookup_report.get('derived_case_indices') != [] or
            lookup_report.get('full_actual_manifest_sha256') != sha(actual_path) or
            lookup_report.get('initial_position_policy') != 'native_patch_position_cache_v1'):
        raise ValueError('Actual source Lookup lineage differs')
    if (sha(_workspace_path(lookup_report['source_volume_manifest'])) !=
            lookup_report['source_volume_manifest_sha256'] or
            lookup_report.get('assembler_sha256') != sha(ROOT /
                'tyres/tools/build_sport225_source_lookup_actual_v5.py')):
        raise ValueError('Actual Lookup input/assembler changed')
    for name, digest in lookup_report['loaded_local_source_sha256'].items():
        if sha(_workspace_path(name)) != digest:
            raise ValueError('Lookup producer source changed')
    for row in spec['cases']:
        case = row['case']
        folder = _workspace_path(row['folder'])
        report_path = folder / 'report.json'
        if (sha(report_path) != row['report_sha256'] or
                sha(report_path) != origin['case_lineage'][case]['report_sha256']):
            raise ValueError('Exported source case report identity differs')
        report = json.loads(report_path.read_text())
        expected = ('sport225_source_patch_case_warm_v7' if case in (0, 1) else
                    'sport225_source_patch_case_warm_actual_v8')
        if (report.get('kind') != expected or report.get('case') != case or
                report.get('actual_source_integrations') != 10 or
                report.get('initial_position_policy') != 'native_patch_position_cache_v1' or
                report.get('tgm_sha256') != origin['tgm_sha256']):
            raise ValueError('Exported source case lineage differs')
        for key, filename, digest_key, size in (
                ('patch_r', 'patch-r16.f64le', 'patch_r_sha256', 128),
                ('patch_d', 'patch-d49x12x13.f32le', 'patch_d_sha256', 30576)):
            payload = _read(folder / filename, report[digest_key], size)
            if payload != raw[key][case*size:(case+1)*size]:
                raise ValueError('Exported case slice differs from its source payload')


def compare(bundle: Path, native: Path = FINAL) -> dict:
    meta = json.loads((bundle / 'manifest.json').read_text())
    if (meta.get('kind') != 'sport225_source_diagnostic_bundle' or
            meta.get('fixture_only') is not False or
            meta.get('source_cases_complete') is not True or
            meta.get('diagnostic_only') is not True or
            meta.get('suitable_for_runtime') is not False or
            meta.get('profile_nodes') != 49 or meta.get('case_count') != 11 or
            meta.get('case_names') != NAMES or
            meta.get('all_110_actual_tests_complete') is not True or
            meta.get('data_origin', {}).get('actual_integrated_fit_tests') != 110 or
            meta['data_origin'].get('integrated_cases') != list(range(11)) or
            meta['data_origin'].get('derived_cases') != []):
        raise ValueError('Actual complete 110-test source bundle required')
    lineage = meta['data_origin']['case_lineage']
    if [row['case'] for row in lineage] != list(range(11)):
        raise ValueError('Eleven explicit ordered source lineages required')
    raw = {}
    for key, size in (('lookup', 1760), ('patch_r', 1408), ('patch_d', 336336)):
        row = meta['files'][key]
        path = (bundle / row['filename']).resolve()
        if not path.is_relative_to(bundle.resolve()) or row['bytes'] != size:
            raise ValueError('Bundle path/size differs')
        raw[key] = _read(path, row['sha256'], size)
    tgm_file = meta['files']['tgm']
    tgm_path = (bundle / tgm_file['filename']).resolve()
    if (not tgm_path.is_relative_to(bundle.resolve()) or
            type(tgm_file['bytes']) is not int or tgm_file['bytes'] <= 0):
        raise ValueError('Bundle TGM path/size differs')
    _read(tgm_path, tgm_file['sha256'], tgm_file['bytes'])
    _source_lineage(meta, raw)
    container_validation = _container(tgm_path, raw)
    native_meta = json.loads((native / 'manifest.json').read_text())
    native_report = json.loads((native / 'report.json').read_text())
    if (meta['data_origin']['tgm_sha256'] != native_meta['tgm_sha256'] or
            native_meta['report_sha256'] != sha(native / 'report.json') or
            native_report.get('kind') != 'sport225_final_idle_lookup_patch' or
            native_report.get('two_read_identity_and_payload_exact') is not True or
            native_report.get('automated_id_raw') != 114):
        raise ValueError('Final native snapshot/TGM identity differs')
    native_lookup = _read(native / 'lookup_record.bin',
                          native_meta['raw_files']['lookup_record.bin'], 1760)
    native_r = _read(native / 'patch_r11.bin',
                     native_meta['raw_files']['patch_r11.bin'], 1408)
    lut_rows = []
    for i, (s, n) in enumerate(zip(struct.unpack('<220d', raw['lookup']),
                                  struct.unpack('<220d', native_lookup))):
        sb, nb = (struct.unpack_from('<Q', data, i*8)[0]
                  for data in (raw['lookup'], native_lookup))
        finite = math.isfinite(s) and math.isfinite(n)
        lut_rows.append(dict(index=i, bitwise_equal=sb == nb,
            source_bits=f'0x{sb:016x}', native_bits=f'0x{nb:016x}',
            finite_absolute_error=abs(s-n) if finite else None))
    cases = []
    for case in range(11):
        sr = raw['patch_r'][case*128:(case+1)*128]
        nr = native_r[case*128:(case+1)*128]
        sd = raw['patch_d'][case*30576:(case+1)*30576]
        name = f'patch_d_case{case:02d}.bin'
        nd = _read(native / name, native_meta['raw_files'][name], 30576)
        sv, nv = struct.unpack('<7644f', sd), struct.unpack('<7644f', nd)
        rs, rn = struct.unpack('<16d', sr), struct.unpack('<16d', nr)
        if not all(map(math.isfinite, (*sv, *nv, *rs, *rn))):
            raise ValueError('Nonfinite Patch R/D is outside this diagnostic scope')
        errors = [s-n for s, n in zip(sv, nv)]
        error_rms = math.sqrt(sum(x*x for x in errors)/7644)
        native_rms = math.sqrt(sum(x*x for x in nv)/7644)
        cases.append(dict(case=case, name=NAMES[case], origin=lineage[case]['origin'],
            r_exact_words=sum(sr[i:i+8] == nr[i:i+8] for i in range(0, 128, 8)),
            r_words=[dict(index=i, source=s, native=n, absolute_error=abs(s-n),
                          relative_error=abs(s-n)/abs(n) if n else None)
                     for i, (s, n) in enumerate(zip(rs, rn))],
            d_exact_words=sum(sd[i:i+4] == nd[i:i+4] for i in range(0, 30576, 4)),
            d_word_count=7644, d_max_absolute_error_pa=max(map(abs, errors)),
            d_rms_absolute_error_pa=error_rms,
            d_rms_error_over_native_rms=error_rms/native_rms if native_rms else None))
    groups = {name: dict(words=hi-lo,
                        exact_words=sum(row['bitwise_equal'] for row in lut_rows[lo:hi]))
              for name, lo, hi in (('header0_8', 0, 9),
                                  ('volume_header9_11', 9, 12),
                                  ('inverse_header12_23', 12, 24),
                                  ('profile24_219', 24, 220))}
    return dict(schema=1, kind='sport225_complete_actual_bundle_posthoc_native',
        bundle_manifest_sha256=sha(bundle / 'manifest.json'),
        native_manifest_sha256=sha(native / 'manifest.json'),
        tgm_sha256=native_meta['tgm_sha256'], oracle_input_to_source_solver=False,
        diagnostic_only=True, suitable_for_runtime=False,
        container_validation=container_validation,
        actual_integrated_fit_tests=110, derived_case_indices=[],
        lookup_exact_words=sum(row['bitwise_equal'] for row in lut_rows),
        lookup_groups=groups, lookup_words=lut_rows, case_count=11, cases=cases,
        patch_r_total_exact_words=sum(row['r_exact_words'] for row in cases),
        patch_r_total_words=176,
        patch_d_total_exact_words=sum(row['d_exact_words'] for row in cases),
        patch_d_total_words=84084, observer_sha256=sha(Path(__file__)),
        limitation='Posthoc comparison after 110 actual source tests of this singleton TGM; three NaN volume headers remain diagnostic.')


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle', type=Path, required=True)
    p.add_argument('--native', type=Path, default=FINAL)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise FileExistsError('Fresh complete-bundle oracle report required')
    result = compare(a.bundle, a.native)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
        ('case_count', 'lookup_exact_words', 'patch_r_total_exact_words', 'patch_d_total_exact_words')}))


if __name__ == '__main__':
    main()
