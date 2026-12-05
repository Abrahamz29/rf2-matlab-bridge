"""Assemble the diagnostic Lookup from 70 real fits in the full 110-test run.

The original V2 assembler retains its mathematics and IEEE singleton branch.
This boundary verifies that all input cases were actually integrated; no
equivalence-derived record or native result can replace a required test.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from build_sport225_patch_warm_all_actual_v8_manifest import validate_manifest
from build_sport225_source_lookup_record_v2 import build as assemble, GRID
from build_sport225_source_patch_volume import TGM, PRECURSOR
from capture_source_sport_case2_entry import sha

KIND = 'sport225_source_lookup_warm_actual_v5'
POLICY = 'native_patch_position_cache_v1'


def build(lookup_manifest: Path, *, tgm: Path = TGM, grid: Path = GRID,
          precursor: Path = PRECURSOR) -> tuple[dict, bytes]:
    actual = validate_manifest(lookup_manifest, required_cases=range(7))
    if (actual.get('initial_position_policy') != POLICY or
            actual.get('actual_integrated_fit_tests') != 70 or
            actual.get('derived_cases') != [] or
            actual.get('tgm_sha256') != sha(tgm) or
            actual.get('structural_grid_sha256') != sha(grid) or
            [(row['case'], row['test']) for row in actual['entries']] !=
                [(case, test) for case in range(7) for test in range(10)] or
            not actual.get('subset_of')):
        raise ValueError('Exactly 70 actual warm Case0..6 fits required')
    parent_path = Path(actual['subset_of'])
    if sha(parent_path) != actual['subset_of_sha256']:
        raise ValueError('Full actual-run manifest changed')
    parent = json.loads(parent_path.read_text())
    if (parent.get('actual_integrated_fit_tests') != 110 or
            parent.get('complete_cases') != list(range(11)) or
            parent.get('derived_cases') != []):
        raise ValueError('This final diagnostic build requires all 110 actual tests')
    report, payload = assemble(lookup_manifest, tgm_path=tgm,
                              grid_path=grid, precursor_path=precursor)
    if (payload is None or report.get('complete_record') is not True or
            report.get('finite_record') is not False or
            report.get('nonfinite_indices') != [9, 10, 11] or
            len(payload) != 1760 or
            len(report['patch_volume']['samples']) != 70 or
            list(report['patch_volume']['completed_case_fits']) !=
                [str(case) for case in range(7)] or
            any(struct.unpack_from('<Q', payload, i*8)[0] !=
                0xfff8000000000000 for i in (9, 10, 11))):
        raise ValueError('Complete actual source singleton IEEE record required')
    base_assembler_sha = report['assembler_sha256']
    report.update(schema=5, kind=KIND, complete_diagnostic_record=True,
        initial_position_policy=POLICY, source_only_ancestry=False,
        actual_integrated_contact_tests=70, total_actual_integrated_fit_tests=110,
        derived_case_indices=[], no_equivalence_substitution=True,
        full_actual_manifest=str(parent_path.resolve()),
        full_actual_manifest_sha256=sha(parent_path),
        source_volume_manifest=str(lookup_manifest.resolve()),
        source_volume_manifest_sha256=sha(lookup_manifest),
        base_assembler_sha256=base_assembler_sha,
        assembler_sha256=sha(Path(__file__)), record_words=220,
        record_bytes=len(payload), record_sha256=hashlib.sha256(payload).hexdigest(),
        limitation='All 110 actual tests are retained; Lookup volume uses the 70 actual Cases0..6 fits. Three native singleton NaNs make this diagnostic data, not a finite production lookup.')
    report['loaded_local_source_sha256'].update({
        'tyres/tools/build_sport225_source_lookup_actual_v5.py': sha(Path(__file__)),
        'tyres/tools/build_sport225_patch_warm_all_actual_v8_manifest.py':
            sha(ROOT / 'tyres/tools/build_sport225_patch_warm_all_actual_v8_manifest.py')})
    report['loaded_local_source_sha256'] = dict(sorted(report['loaded_local_source_sha256'].items()))
    return report, payload


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lookup-manifest', type=Path, required=True)
    p.add_argument('--tgm', type=Path, default=TGM)
    p.add_argument('--grid', type=Path, default=GRID)
    p.add_argument('--precursor', type=Path, default=PRECURSOR)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise FileExistsError('Fresh final actual diagnostic output required')
    report, payload = build(a.lookup_manifest, tgm=a.tgm, grid=a.grid,
                            precursor=a.precursor)
    a.out.mkdir(parents=True)
    (a.out / 'lookup-record220.f64le').write_bytes(payload)
    (a.out / 'report.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: report[key] for key in
        ('complete_diagnostic_record', 'record_words', 'actual_integrated_contact_tests',
         'total_actual_integrated_fit_tests', 'derived_case_indices')}))


if __name__ == '__main__':
    main()
