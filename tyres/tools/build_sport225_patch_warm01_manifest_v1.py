"""Bind actual warm Case0/1 Patch completions to an R/D input manifest.

Case0/Test0 is the single genuine legacy completion. The next nineteen tests
must be real fast_block_v7_warm completions from the native-order position
cache route. No singleton-derived case is recorded as integrated here.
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
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.tgm_input import load_tgm

JOURNAL = ROOT / 'tyres/output/reconstruction/sport225-patch-cases0t1-to1-warm-v7-20261205/journal.json'
ROUTE = '0x14099f260.c:2343-2501'
POLICY = 'native_patch_position_cache_v1'


def _path(value: str | Path) -> Path:
    candidate = Path(value)
    result = (ROOT / candidate).resolve() if not candidate.is_absolute() else candidate.resolve()
    if not result.is_relative_to(ROOT):
        raise ValueError('Warm Patch input outside retained workspace')
    return result


def _branch(case: int, test: int) -> str:
    if test == 0:
        return 'fresh_test0'
    return 'restored_latest_test1' if test == 1 else 'extrapolated_two_terminal'


def build(journal_path: Path = JOURNAL) -> dict:
    journal_path = _path(journal_path)
    journal_bytes = journal_path.read_bytes()
    journal = json.loads(journal_bytes)
    if journal.get('schema') != 1 or not isinstance(journal.get('completed'), list):
        raise ValueError('V7 warm journal schema required')
    args = journal['args']
    tgm, grid, first_entry = (_path(args[key]) for key in ('tgm', 'grid', 'initial_entry'))
    initial_meta = json.loads((first_entry / 'manifest.json').read_text())
    if (args.get('start_case'), args.get('start_test'), args.get('end_case')) != (0, 1, 1) or \
            args.get('tgm_sha256') != sha(tgm) or args.get('grid_sha256') != sha(grid) or \
            args.get('initial_entry_manifest_sha256') != sha(first_entry / 'manifest.json') or \
            args.get('initial_positions_sha256') != sha(first_entry / 'positions.f64le') or \
            args.get('series_source_sha256') != sha(ROOT / 'tyres/tools/run_sport_patch_warm_v7_series.py') or \
            args.get('handoff_source_sha256') != sha(ROOT / 'tyres/tools/prepare_sport_patch_next_warm_v7.py') or \
            args.get('solver_source_sha256') != sha(ROOT / 'tyres/tools/solve_patch_contact_warm_v7_bounded.py') or \
            args.get('selector_source_sha256') != sha(ROOT / 'tyres/reconstruction/qsa_patch_warm_start_v1.py') or \
            (initial_meta.get('next_case'), initial_meta.get('next_test'),
             initial_meta.get('entry_derivation')) != (0, 1, 'real_legacy_predecessor') or \
            (initial_meta.get('position_branch'), initial_meta.get('selected_positions_sha256')) != \
                ('restored_latest_test1', sha(first_entry / 'positions.f64le')) or \
            journal.get('initial_parent', {}).get('derivation') != 'real_legacy_predecessor':
        raise ValueError('Warm Case0/1 journal/initial entry source identity differs')
    model = load_tgm(tgm).require_valid()
    geometry = geometry_from_tgm(model)
    inner_x = tuple(node.inner[0] for node in geometry)
    rim = rim_volume_from_tgm(model)
    parent_report = _path(journal['initial_parent']['report'])
    parent_checkpoint = _path(journal['initial_parent']['checkpoint'])
    if (parent_report.with_suffix('.checkpoint') != parent_checkpoint or
            initial_meta.get('previous_report_sha256') != sha(parent_report) or
            initial_meta.get('previous_checkpoint_manifest_sha256') !=
                sha(parent_checkpoint / 'manifest.json') or
            _path(initial_meta['previous_report']) != parent_report or
            _path(initial_meta['previous_checkpoint']) != parent_checkpoint):
        raise ValueError('Genuine legacy Case0/Test0 parent differs')
    parent_sample = source_sample(parent_report, case=0, test=0,
        model=model, inner_x=inner_x, rim_volume=rim)
    grouped = {0: [dict(case=0, test=0,
        report=parent_report.relative_to(ROOT).as_posix(),
        report_sha256=parent_sample['report_sha256'],
        checkpoint_manifest_sha256=parent_sample['checkpoint_manifest_sha256'],
        backend='legacy_actual_source', position_branch='fresh_test0',
        steps=parent_sample['steps'], residual_n=parent_sample['residual_n'])], 1: []}
    expected = (0, 1)
    previous_report_sha = sha(parent_report)
    previous_checkpoint_sha = sha(parent_checkpoint / 'manifest.json')
    for row in journal['completed']:
        case, test = row['case'], row['test']
        if (case, test) != expected or case not in grouped:
            raise ValueError('V7 warm completions must be in strict physical order')
        report_path, checkpoint, entry = (_path(row[key]) for key in
                                          ('report', 'checkpoint', 'entry'))
        positions = _path(row['positions'])
        if report_path.with_suffix('.checkpoint') != checkpoint or \
                positions != entry / 'positions.f64le':
            raise ValueError('V7 warm report/checkpoint/entry path differs')
        report = json.loads(report_path.read_text())
        checkpoint_meta = json.loads((checkpoint / 'manifest.json').read_text())
        entry_meta = json.loads((entry / 'manifest.json').read_text())
        position_sha = sha(positions)
        proof = entry_meta.get('selector_proof', {})
        branch = _branch(case, test)
        if ((report.get('case'), report.get('test'), report.get('backend'),
             report.get('complete'), report.get('stopped')) !=
                (case, test, 'fast_block_v7_warm', True, 'converged_block') or
            report.get('source_only') is not False or
            checkpoint_meta.get('provenance') != report.get('provenance') or
            report['provenance'].get('entry_manifest_sha256') != sha(entry / 'manifest.json') or
            report['provenance'].get('selected_positions_sha256') != position_sha or
            report['provenance'].get('position_branch') != branch or
            report['provenance'].get('previous_report_sha256') != previous_report_sha or
            report['provenance'].get('previous_checkpoint_manifest_sha256') != previous_checkpoint_sha or
            (entry_meta.get('next_case'), entry_meta.get('next_test')) != (case, test) or
            entry_meta.get('position_branch') != branch or
            entry_meta.get('positions_sha256') != position_sha or
            entry_meta.get('selected_positions_sha256') != position_sha or
            entry_meta.get('previous_report_sha256') != previous_report_sha or
            entry_meta.get('previous_checkpoint_manifest_sha256') != previous_checkpoint_sha or
            proof.get('native_route') != ROUTE or proof.get('branch') != branch or
            proof.get('selected_sha256') != position_sha or
            entry_meta.get('selector_producer_sha256') != args['selector_source_sha256']):
            raise ValueError(f'Case{case}/Test{test} warm position/provenance differs')
        sample = source_sample(report_path, case=case, test=test,
            model=model, inner_x=inner_x, rim_volume=rim)
        if (row.get('sample_report_sha256') != sample['report_sha256'] or
                row.get('sample_checkpoint_manifest_sha256') !=
                    sample['checkpoint_manifest_sha256']):
            raise ValueError('V7 warm journal sample digest differs')
        grouped[case].append(dict(case=case, test=test,
            report=report_path.relative_to(ROOT).as_posix(),
            report_sha256=sample['report_sha256'],
            checkpoint_manifest_sha256=sample['checkpoint_manifest_sha256'],
            entry=entry.relative_to(ROOT).as_posix(),
            positions=positions.relative_to(ROOT).as_posix(),
            entry_manifest_sha256=sha(entry / 'manifest.json'),
            selected_positions_sha256=position_sha,
            backend='fast_block_v7_warm', position_branch=branch,
            steps=sample['steps'], residual_n=sample['residual_n']))
        previous_report_sha = sample['report_sha256']
        previous_checkpoint_sha = sample['checkpoint_manifest_sha256']
        expected = (case + 1, 0) if test == 9 else (case, test + 1)
    complete = [case for case in (0, 1) if len(grouped[case]) == 10]
    entries = [{key: row[key] for key in ('case', 'test', 'report',
               'report_sha256', 'checkpoint_manifest_sha256')}
               for case in complete for row in grouped[case]]
    inventory = {str(case): dict(completed_tests=len(grouped[case]),
                 missing_tests=list(range(len(grouped[case]), 10)),
                 observed_rows=grouped[case]) for case in (0, 1)}
    return dict(schema=1, kind='sport225_source_patch_volume_input',
        input_origin='source_native_seeded', source_only=False,
        initial_position_policy=POLICY, entries=entries,
        complete_cases=complete, inventory=inventory,
        missing_tests_by_case={str(case): inventory[str(case)]['missing_tests']
                               for case in (0, 1)},
        tgm_sha256=model.sha256, structural_grid_sha256=sha(grid),
        legacy_case0_test0_report_sha256=parent_sample['report_sha256'],
        legacy_case0_test0_checkpoint_manifest_sha256=
            parent_sample['checkpoint_manifest_sha256'],
        initial_entry_manifest_sha256=sha(first_entry / 'manifest.json'),
        journal_snapshot_sha256=hashlib.sha256(journal_bytes).hexdigest(),
        producer_sha256=sha(Path(__file__)),
        limitation='Actual legacy Case0/Test0 plus only genuine warm V7 completions; no virtual singleton cases or cold Case1 tests.')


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
