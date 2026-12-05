"""Complete the diagnostic singleton Lookup using certified case equivalence.

Cases0/1 contribute twenty genuinely integrated contact tests. Cases2..6
reuse Case1 only after the separate deterministic-cycle certificate passes.
This never labels derived cases as independently integrated checkpoints and
never reads a native oracle. The resulting NaN record is not a production TGM.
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

from build_sport225_source_lookup_record_v2 import _precursor, _word, GRID
from build_sport225_source_patch_volume import build as build_volume, PRECURSOR, TGM
from capture_source_sport_case2_entry import sha
from certify_sport225_patch_singleton_equivalence_v1 import validate_certificate
from tyres.reconstruction.qsa_volume import VolumeCase
from tyres.reconstruction.qsa_volume_ieee_v2 import lookup_volume_coefficients_ieee
from tyres.reconstruction.tgm_input import load_tgm


def build(certificate_path: Path, *, precursor_path: Path = PRECURSOR,
          tgm_path: Path = TGM, grid_path: Path = GRID) -> tuple[dict, bytes]:
    proof = validate_certificate(certificate_path)
    model = load_tgm(tgm_path).require_valid()
    query = tuple(model.axes[key][0] for key in
                  ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    if (proof.get('kind') != 'sport225_patch_singleton_deterministic_equivalence' or
            proof.get('certified') is not True or
            proof.get('source_only') is not False or
            proof.get('input_origin') != 'source_native_seeded' or
            proof.get('tgm_sha256') != model.sha256 or
            proof.get('grid_sha256') != sha(grid_path) or
            any(len(model.axes[key]) != 1 for key in
                ('GaugePressure', 'CarcassTemperature', 'RotationSquared')) or
            len(model.nodes) != 49):
        raise ValueError('Certified one-point Sport225 cycle required')
    derived = proof['derived_cases']
    if ([row['case'] for row in derived] != list(range(1, 7)) or
            any(row['kind'] != 'deterministic_equivalence' or
                row['actual_source_solver_case'] != (row['case'] == 1)
                for row in derived)):
        raise ValueError('Case1 representative and derived Cases2..6 required')
    precursor, values = _precursor(precursor_path, model=model, grid=grid_path)
    manifest_path = Path(proof['input_manifest'])
    if sha(manifest_path) != proof['input_manifest_sha256']:
        raise ValueError('Certified twenty-test manifest changed')
    manifest = json.loads(manifest_path.read_text())
    if ([(row['case'], row['test']) for row in manifest['entries']] !=
            [(case, test) for case in range(2) for test in range(10)]):
        raise ValueError('Exactly twenty real Case0/1 tests required')
    volume = build_volume(manifest_path, tgm_path=tgm_path,
                          precursor_path=precursor_path)
    if (len(volume['samples']) != 20 or
            set(volume['completed_case_fits']) != {'0', '1'} or
            volume['structural_grid_sha256'] != sha(grid_path)):
        raise ValueError('Real source volume sample inventory differs')
    fits = volume['completed_case_fits']
    source_rd = Path(proof['source_rd_dir'])
    if sha(source_rd / 'report.json') != proof['source_rd_report_sha256']:
        raise ValueError('Certified source Case1 R/D report changed')
    rd_report = json.loads((source_rd / 'report.json').read_text())
    if (rd_report['case'] != 1 or rd_report['complete'] is not True or
            struct.pack('<4d', *fits['1']['coefficients']) !=
            struct.pack('<4d', *rd_report['patch_r16'][10:14])):
        raise ValueError('Volume fit and certified Case1 R coefficients differ')
    case_rows = [dict(case=case, origin='source_integrated' if case <= 1 else
                     'deterministic_equivalence', representative_case=case if case <= 1 else 1,
                     coefficients=fits[str(case if case <= 1 else 1)]['coefficients'])
                 for case in range(7)]
    cases = tuple(VolumeCase(*query, tuple(row['coefficients'])) for row in case_rows)
    blend = lookup_volume_coefficients_ieee(cases, query, values[8])
    origins = {row['index']: row['origin'] for row in precursor['words']}
    for index, value in zip((9, 10, 11), blend['header8_11'][1:]):
        values[index] = value
        origins[index] = 'source_volume_blend_with_certified_singleton_case_equivalence'
    if set(values) != set(range(220)):
        raise ValueError('Complete diagnostic Lookup index inventory required')
    payload = struct.pack('<220d', *(values[i] for i in range(220)))
    words = [_word(i, values[i], origins[i]) for i in range(220)]
    nonfinite = [row['index'] for row in words if row['classification'] != 'finite']
    if nonfinite != [9, 10, 11] or any(words[i]['binary64_bits'] !=
            '0xfff8000000000000' for i in nonfinite):
        raise ValueError('Observed singleton IEEE branch was not reproduced from source fits')
    result = dict(schema=3, kind='sport225_source_singleton_lookup_by_equivalence',
                  complete_diagnostic_record=True, finite_record=False,
                  suitable_for_runtime=False, source_only_ancestry=False,
                  initial_control_ancestry=precursor['initial_control_ancestry'],
                  real_integrated_contact_tests=20,
                  real_crosscase_test0_gate=proof['actual_case2_test0'],
                  derived_case_indices=[2, 3, 4, 5, 6],
                  no_new_solver_checkpoints=True,
                  tgm_sha256=model.sha256, structural_grid_sha256=sha(grid_path),
                  source_precursor_sha256=sha(precursor_path),
                  certificate_sha256=sha(certificate_path),
                  source_volume_manifest_sha256=sha(manifest_path),
                  source_case1_rd_report_sha256=sha(source_rd / 'report.json'),
                  assembler_sha256=sha(Path(__file__)),
                  record_words=220, record_bytes=len(payload),
                  record_sha256=hashlib.sha256(payload).hexdigest(),
                  nonfinite_indices=nonfinite, query=list(query),
                  case_volume_coefficients=case_rows, real_source_volume_report=volume,
                  words=words,
                  limitation='Singleton-axis diagnostic record with three IEEE NaNs; derived cases are not independent integrations or native validations')
    loaded = {path.relative_to(ROOT).as_posix(): sha(path)
              for module in tuple(sys.modules.values())
              if (value := getattr(module, '__file__', None)) and
              (path := Path(value).resolve()).suffix == '.py' and path.is_relative_to(ROOT)}
    result['loaded_local_source_sha256'] = dict(sorted(loaded.items()))
    return result, payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--certificate', type=Path, required=True)
    parser.add_argument('--precursor', type=Path, default=PRECURSOR)
    parser.add_argument('--tgm', type=Path, default=TGM)
    parser.add_argument('--grid', type=Path, default=GRID)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh diagnostic output folder')
    report, payload = build(args.certificate, precursor_path=args.precursor,
                            tgm_path=args.tgm, grid_path=args.grid)
    args.out.mkdir(parents=True)
    (args.out / 'lookup-record220.f64le').write_bytes(payload)
    (args.out / 'report.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: report[key] for key in
                      ('complete_diagnostic_record', 'record_words', 'finite_record',
                       'real_integrated_contact_tests', 'derived_case_indices')}))


if __name__ == '__main__':
    main()
