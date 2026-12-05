"""Inventory genuine converged V6 Patch tests for Cases7..10 R/D production.

The V5 30k segment is admitted only through the explicit V5-to-V6 migration.
Only full ten-test V6 case groups become R/D `entries`; partial work is an
inventory, never a synthetic completion.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from build_sport225_source_patch_volume import source_sample
from build_sport225_source_lookup_precursor import rim_volume_from_tgm
from capture_source_sport_case2_entry import sha
from certify_sport225_patch_singleton_equivalence_v1 import validate_certificate
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.tgm_input import load_tgm

JOURNAL = ROOT / 'tyres/output/reconstruction/sport225-patch-cases7to10-block-v6-20261205/journal.json'


def _within(path: str | Path) -> Path:
    value = Path(path)
    value = (ROOT / value).resolve() if not value.is_absolute() else value.resolve()
    if not value.is_relative_to(ROOT):
        raise ValueError(f'V6 input outside workspace: {value}')
    return value


def build(journal_path: Path = JOURNAL) -> dict:
    journal_path = _within(journal_path)
    journal_bytes = journal_path.read_bytes()
    journal = json.loads(journal_bytes)
    if journal.get('schema') != 1 or not isinstance(journal.get('completed'), list):
        raise ValueError('V6 series journal schema required')
    args = journal['args']
    cert_path = _within(args['certificate'])
    cert = validate_certificate(cert_path)
    tgm = _within(args['tgm'])
    grid = _within(args['grid'])
    initial = _within(args['initial_entry'])
    migration = _within(args['migration'])
    migration_meta = json.loads((migration / 'manifest.json').read_text())
    initial_meta = json.loads((initial / 'manifest.json').read_text())
    if (cert.get('certified') is not True or
            args.get('certificate_sha256') != sha(cert_path) or
            args.get('tgm_sha256') != cert['tgm_sha256'] or
            args.get('grid_sha256') != cert['grid_sha256'] or
            args.get('initial_entry_manifest_sha256') != sha(initial / 'manifest.json') or
            args.get('migration_manifest_sha256') != sha(migration / 'manifest.json') or
            args.get('series_source_sha256') != sha(ROOT / 'tyres/tools/run_sport_patch_cases7_10_block_v6_series.py') or
            args.get('handoff_source_sha256') != sha(ROOT / 'tyres/tools/prepare_sport_patch_next_block_v6.py') or
            args.get('solver_source_sha256') != sha(ROOT / 'tyres/tools/solve_patch_contact_fast_block_v6_bounded.py') or
            args.get('origins') != {'grid_origin': 'source_native_seeded',
                                    'controls_origin': 'source_native_seeded',
                                    'history_origin': 'source_native_seeded'} or
            (initial_meta.get('next_case'), initial_meta.get('next_test'),
             initial_meta.get('entry_derivation'),
             initial_meta.get('certification_sha256')) !=
                (7, 0, 'certified_equivalence', sha(cert_path)) or
            (migration_meta.get('case'), migration_meta.get('test'),
             migration_meta.get('parent_steps')) != (7, 0, 30000)):
        raise ValueError('V6 certificate, migration or source identity differs')
    model = load_tgm(tgm).require_valid()
    if model.sha256 != cert['tgm_sha256'] or sha(grid) != cert['grid_sha256']:
        raise ValueError('V6 TGM/grid identity differs')
    geometry = geometry_from_tgm(model)
    inner_x = tuple(x.inner[0] for x in geometry)
    rim = rim_volume_from_tgm(model)
    grouped = {case: [] for case in range(7, 11)}
    expected = (7, 0)
    for row in journal['completed']:
        case, test = row['case'], row['test']
        if (case, test) != expected or case not in grouped:
            raise ValueError('Completed V6 tests must be consecutive')
        report_path = _within(row['report'])
        checkpoint = _within(row['checkpoint'])
        entry = _within(row['entry'])
        if report_path.with_suffix('.checkpoint') != checkpoint:
            raise ValueError('V6 report/checkpoint identity differs')
        report = json.loads(report_path.read_text())
        checkpoint_meta = json.loads((checkpoint / 'manifest.json').read_text())
        entry_meta = json.loads((entry / 'manifest.json').read_text())
        derivation = 'certified_equivalence' if (case, test) == (7, 0) else 'real_v6_predecessor'
        row_migration = _within(row['migration']) if row['migration'] else None
        if ((row_migration == migration) != ((case, test) == (7, 0)) or
                (report.get('case'), report.get('test'), report.get('backend'),
                 report.get('complete'), report.get('stopped')) !=
                    (case, test, 'fast_block_v6', True, 'converged_block') or
                report.get('source_only') is not False or
                report.get('migration_path') != str(migration) or
                checkpoint_meta.get('provenance') != report.get('provenance') or
                report['provenance'].get('entry_manifest_sha256') != sha(entry / 'manifest.json') or
                report['provenance'].get('certification_sha256') != sha(cert_path) or
                report['provenance'].get('migration_manifest_sha256') != sha(migration / 'manifest.json') or
                entry_meta.get('certification_sha256') != sha(cert_path) or
                (entry_meta.get('next_case'), entry_meta.get('next_test')) != (case, test) or
                entry_meta.get('entry_derivation') != derivation or
                (case, test) == (7, 0) and entry != initial or
                (case, test) != (7, 0) and
                    entry_meta.get('root_migration_manifest_sha256') != sha(migration / 'manifest.json')):
            raise ValueError(f'Case{case}/Test{test} real V6 completion/lineage differs')
        checked = source_sample(report_path, case=case, test=test,
                                model=model, inner_x=inner_x, rim_volume=rim)
        grouped[case].append(dict(case=case, test=test,
            report=report_path.relative_to(ROOT).as_posix(),
            report_sha256=checked['report_sha256'],
            checkpoint_manifest_sha256=checked['checkpoint_manifest_sha256'],
            entry_manifest_sha256=sha(entry / 'manifest.json'),
            entry_derivation=derivation,
            migration_manifest_sha256=sha(migration / 'manifest.json'),
            steps=checked['steps'], residual_n=checked['residual_n']))
        expected = (case + 1, 0) if test == 9 else (case, test + 1)
    complete = [case for case, rows in grouped.items() if len(rows) == 10]
    entries = [{key: row[key] for key in ('case', 'test', 'report',
               'report_sha256', 'checkpoint_manifest_sha256')}
               for case in complete for row in grouped[case]]
    inventory = {str(case): dict(completed_tests=len(grouped[case]),
                 missing_tests=list(range(len(grouped[case]), 10)),
                 observed_rows=grouped[case]) for case in range(7, 11)}
    return dict(schema=1, kind='sport225_source_patch_volume_input',
        purpose='PatchR/D Cases7..10 only', do_not_pass_to_volume_0_6=True,
        input_origin='source_native_seeded', source_only=False,
        entries=entries, complete_cases=complete,
        missing_tests_by_case={str(case): inventory[str(case)]['missing_tests']
                               for case in range(7, 11)}, inventory=inventory,
        tgm_sha256=model.sha256, structural_grid_sha256=sha(grid),
        certificate_sha256=sha(cert_path), certificate_path=str(cert_path),
        initial_entry_manifest_sha256=sha(initial / 'manifest.json'),
        v5_to_v6_migration_manifest_sha256=sha(migration / 'manifest.json'),
        v6_journal_snapshot_sha256=hashlib.sha256(journal_bytes).hexdigest(),
        producer_sha256=sha(Path(__file__)),
        limitation='Only genuine converged V6 tests enter full ten-test R/D; V5 parent contributes only via explicit migration, not an extra test.')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--journal', type=Path, default=JOURNAL)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh manifest path')
    result = build(args.journal)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'complete_cases': result['complete_cases'],
                      'missing_tests_by_case': result['missing_tests_by_case']}))


if __name__ == '__main__':
    main()
