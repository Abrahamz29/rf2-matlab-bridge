"""Join actual warm Case0/1 and Case2..10 solver completions for Patch R/D.

The V8 journal is embedded verbatim in every output manifest, so later
validation does not depend on a mutable live journal. Only full ten-test
cases become R/D entries. A separate 0..6 subset is emitted only after its
seventy real fit tests are complete.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from build_sport225_patch_warm01_manifest_v1 import build as build_warm01
from build_sport225_source_patch_volume import source_sample
from build_sport225_source_lookup_precursor import rim_volume_from_tgm
from capture_source_sport_case2_entry import sha
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.solve_patch_contact_warm_v7_bounded import v7_provenance

POLICY = 'native_patch_position_cache_v1'
ROUTE = '0x14099f260.c:2343-2501'
V8_JOURNAL = ROOT / 'tyres/output/reconstruction/sport225-patch-cases2to10-warm-all-actual-v8-20261205/journal.json'


def _path(value: str | Path) -> Path:
    value = Path(value)
    path = (ROOT / value).resolve() if not value.is_absolute() else value.resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError('All-actual input outside retained workspace')
    return path


def _branch(test: int) -> str:
    return 'fresh_test0' if test == 0 else (
        'restored_latest_test1' if test == 1 else 'extrapolated_two_terminal')


def _build(warm01_manifest_path: Path, v8_journal_bytes: bytes) -> dict:
    warm01_manifest_path = _path(warm01_manifest_path)
    warm01_bytes = warm01_manifest_path.read_bytes()
    warm01 = json.loads(warm01_bytes)
    if (warm01.get('schema') != 1 or
            warm01.get('kind') != 'sport225_source_patch_volume_input' or
            warm01.get('initial_position_policy') != POLICY or
            warm01.get('complete_cases') != [0, 1] or
            len(warm01.get('entries', [])) != 20 or
            warm01.get('producer_sha256') != sha(ROOT /
                'tyres/tools/build_sport225_patch_warm01_manifest_v1.py')):
        raise ValueError('Frozen actual warm Case0/1 full20 manifest required')
    # The original 0/1 series ends at Case1/Test9 and is not resumed for V8.
    warm01_now = build_warm01()
    if warm01_now != warm01:
        raise ValueError('Warm Case0/1 source journal or solved inputs changed')
    journal = json.loads(v8_journal_bytes)
    if ((journal.get('schema'), journal.get('kind')) !=
            (1, 'sport225_patch_warm_all_actual_v8') or
            not isinstance(journal.get('completed'), list)):
        raise ValueError('Actual V8 warm journal required')
    args = journal['args']
    order = [(case, test) for case in range(2, 11) for test in range(10)]
    completed_pairs = [(row['case'], row['test']) for row in journal['completed']]
    if (len(completed_pairs) > len(order) or
            completed_pairs != order[:len(completed_pairs)]):
        raise ValueError('V8 journal contains reordered or extra completions')
    next_pair = (order[len(completed_pairs)] if len(completed_pairs) < len(order)
                 else (11, 0))
    if (journal.get('next_case'), journal.get('next_test')) != next_pair:
        raise ValueError('V8 next-test cursor differs from actual completions')
    current = journal.get('current')
    if current is not None and (current.get('case'), current.get('test')) != next_pair:
        raise ValueError('V8 current test differs from next completion')
    previous = journal.get('previous')
    if completed_pairs and (previous is None or
            _path(previous['report']) != _path(journal['completed'][-1]['report']) or
            _path(previous['checkpoint']) != _path(journal['completed'][-1]['checkpoint']) or
            _path(previous['entry']) != _path(journal['completed'][-1]['entry'])):
        raise ValueError('V8 predecessor differs from final completion')
    tgm, grid, first_entry = (_path(args[key]) for key in ('tgm', 'grid', 'initial_entry'))
    first_meta = json.loads((first_entry / 'manifest.json').read_text())
    first_proof = first_meta.get('selector_proof', {})
    parent = journal['initial_parent']
    parent_report, parent_checkpoint, parent_entry = (_path(parent[key]) for key in
                                                       ('report', 'checkpoint', 'entry'))
    last_warm = warm01['inventory']['1']['observed_rows'][-1]
    if ((args.get('start_case'), args.get('start_test'), args.get('end_case')) !=
            (2, 0, 10) or
            args.get('tgm_sha256') != sha(tgm) or
            args.get('grid_sha256') != sha(grid) or
            warm01.get('tgm_sha256') != sha(tgm) or
            warm01.get('structural_grid_sha256') != sha(grid) or
            args.get('initial_entry_manifest_sha256') != sha(first_entry / 'manifest.json') or
            args.get('initial_positions_sha256') != sha(first_entry / 'positions.f64le') or
            args.get('runner_source_sha256') != sha(ROOT /
                'tyres/tools/run_sport_patch_warm_all_actual_v8_series.py') or
            args.get('handoff_source_sha256') != sha(ROOT /
                'tyres/tools/prepare_sport_patch_next_warm_v7.py') or
            args.get('solver_source_sha256') != sha(ROOT /
                'tyres/tools/solve_patch_contact_warm_v7_bounded.py') or
            args.get('selector_source_sha256') != sha(ROOT /
                'tyres/reconstruction/qsa_patch_warm_start_v1.py') or
            args.get('initial_parent_report_sha256') != last_warm['report_sha256'] or
            _path(args['initial_parent_report']) != parent_report or
            args.get('initial_parent_checkpoint_manifest_sha256') !=
                last_warm['checkpoint_manifest_sha256'] or
            parent.get('derivation') != 'real_v7_warm_predecessor' or
            sha(parent_report) != last_warm['report_sha256'] or
            sha(parent_checkpoint / 'manifest.json') !=
                last_warm['checkpoint_manifest_sha256'] or
            parent_entry != _path(last_warm['entry']) or
            (first_meta.get('next_case'), first_meta.get('next_test'),
             first_meta.get('entry_derivation'), first_meta.get('position_branch')) !=
                (2, 0, 'real_v7_warm_predecessor', 'fresh_test0') or
            first_meta.get('previous_report_sha256') != last_warm['report_sha256'] or
            first_meta.get('previous_checkpoint_manifest_sha256') !=
                last_warm['checkpoint_manifest_sha256'] or
            first_meta.get('selected_positions_sha256') !=
                sha(first_entry / 'positions.f64le') or
            first_proof.get('native_route') != ROUTE or
            first_proof.get('branch') != 'fresh_test0' or
            first_proof.get('selected_sha256') !=
                sha(first_entry / 'positions.f64le')):
        raise ValueError('V8 actual Case1→Case2 source entry/journal identity differs')
    if args.get('seeded_test0_report'):
        seed = _path(args['seeded_test0_report'])
        if (args.get('seeded_test0_report_sha256') != sha(seed) or
                args.get('seeded_test0_checkpoint_manifest_sha256') !=
                    sha(seed.with_suffix('.checkpoint') / 'manifest.json')):
            raise ValueError('Seeded genuine Case2/Test0 changed')
    else:
        seed = None
        if (args.get('seeded_test0_report_sha256') is not None or
                args.get('seeded_test0_checkpoint_manifest_sha256') is not None):
            raise ValueError('Unexpected V8 seed hash without report')
    model = load_tgm(tgm).require_valid()
    inner_x = tuple(node.inner[0] for node in geometry_from_tgm(model))
    rim = rim_volume_from_tgm(model)
    grouped = {case: list(warm01['inventory'][str(case)]['observed_rows'])
               for case in (0, 1)}
    grouped.update({case: [] for case in range(2, 11)})
    expected = (2, 0)
    previous_report_sha = last_warm['report_sha256']
    previous_checkpoint_sha = last_warm['checkpoint_manifest_sha256']
    for row in journal['completed']:
        case, test = row['case'], row['test']
        if (case, test) != expected or case not in grouped:
            raise ValueError('Actual V8 completions must be in strict physical order')
        report_path, checkpoint, entry, positions = (_path(row[key]) for key in
            ('report', 'checkpoint', 'entry', 'positions'))
        branch = _branch(test)
        if (report_path.with_suffix('.checkpoint') != checkpoint or
                positions != entry / 'positions.f64le' or
                (case, test) == (2, 0) and
                    (entry != first_entry or seed is not None and report_path != seed)):
            raise ValueError('Actual V8 report/entry/seed identity differs')
        report = json.loads(report_path.read_text())
        checkpoint_meta = json.loads((checkpoint / 'manifest.json').read_text())
        entry_meta = json.loads((entry / 'manifest.json').read_text())
        proof = entry_meta.get('selector_proof', {})
        position_sha = sha(positions)
        if ((report.get('case'), report.get('test'), report.get('backend'),
             report.get('complete'), report.get('stopped')) !=
                (case, test, 'fast_block_v7_warm', True, 'converged_block') or
            report.get('source_only') is not False or
            row.get('report_sha256') != sha(report_path) or
            row.get('checkpoint_manifest_sha256') != sha(checkpoint / 'manifest.json') or
            row.get('entry_manifest_sha256') != sha(entry / 'manifest.json') or
            row.get('selected_positions_sha256') != position_sha or
            row.get('steps') != report.get('steps') or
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
            raise ValueError(f'Case{case}/Test{test} real V8 warm proof differs')
        expected_provenance = v7_provenance(tgm=tgm, grid=grid,
            entry=entry, case=case, test=test,
            plane_offset_m=report['plane_offset_m'])
        if expected_provenance != report['provenance']:
            raise ValueError('Recomputed V7 source provenance differs')
        sample = source_sample(report_path, case=case, test=test,
            model=model, inner_x=inner_x, rim_volume=rim)
        if (sample['report_sha256'] != row['report_sha256'] or
                sample['checkpoint_manifest_sha256'] !=
                    row['checkpoint_manifest_sha256'] or
                sample['steps'] != row['steps'] or
                sample['residual_n'] != row['residual_n']):
            raise ValueError('Actual V8 source sample/reported residual differs')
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
    complete = [case for case in range(11) if len(grouped[case]) == 10]
    entries = [{key: row[key] for key in ('case', 'test', 'report',
               'report_sha256', 'checkpoint_manifest_sha256')}
               for case in complete for row in grouped[case]]
    inventory = {str(case): dict(completed_tests=len(grouped[case]),
                 missing_tests=list(range(len(grouped[case]), 10)),
                 observed_rows=grouped[case]) for case in range(11)}
    return dict(schema=1, kind='sport225_source_patch_volume_input',
        source_only=False, input_origin='source_native_seeded',
        initial_position_policy=POLICY, derived_cases=[],
        actual_integrated_fit_tests=len(entries),
        entries=entries, complete_cases=complete, inventory=inventory,
        missing_tests_by_case={str(case): inventory[str(case)]['missing_tests']
                               for case in range(11)},
        tgm_sha256=model.sha256, structural_grid_sha256=sha(grid),
        warm01_manifest_path=str(warm01_manifest_path),
        warm01_manifest_sha256=hashlib.sha256(warm01_bytes).hexdigest(),
        v8_journal_snapshot_json_utf8=v8_journal_bytes.decode('utf-8'),
        v8_journal_snapshot_sha256=hashlib.sha256(v8_journal_bytes).hexdigest(),
        producer_sha256=sha(Path(__file__)),
        limitation='Only genuine completed ten-test cases enter R/D; no derived cases, no native final Patch or Lookup data.')


def build(warm01_manifest_path: Path, v8_journal_path: Path = V8_JOURNAL) -> dict:
    return _build(warm01_manifest_path, _path(v8_journal_path).read_bytes())


def validate_manifest(path: Path, required_cases=()) -> dict:
    path = _path(path)
    saved = json.loads(path.read_text())
    if saved.get('subset_of'):
        parent_path = _path(saved['subset_of'])
        parent = validate_manifest(parent_path, required_cases=range(7))
        expected = lookup_subset(parent, parent_path)
    else:
        raw = saved.get('v8_journal_snapshot_json_utf8')
        if not isinstance(raw, str):
            raise ValueError('Immutable V8 journal snapshot required')
        expected = _build(_path(saved['warm01_manifest_path']), raw.encode('utf-8'))
    if expected != saved:
        raise ValueError('All-actual manifest or retained source evidence changed')
    if any(case not in saved['complete_cases'] for case in required_cases):
        raise ValueError('Required actual ten-test cases not complete')
    return saved


def lookup_subset(parent: dict, parent_path: Path) -> dict:
    if parent.get('complete_cases', [])[:7] != list(range(7)):
        raise ValueError('Actual Cases0..6 must each have ten fit tests')
    return dict(schema=1, kind='sport225_source_patch_volume_input',
        source_only=False, input_origin='source_native_seeded',
        initial_position_policy=POLICY, derived_cases=[],
        actual_integrated_fit_tests=70,
        entries=[row for row in parent['entries'] if row['case'] in range(7)],
        complete_cases=list(range(7)),
        tgm_sha256=parent['tgm_sha256'],
        structural_grid_sha256=parent['structural_grid_sha256'],
        subset_of=str(parent_path.resolve()), subset_of_sha256=sha(parent_path),
        producer_sha256=sha(Path(__file__)),
        limitation='Exactly seventy genuine actual Case0..6 fit tests; tangential Cases7..10 excluded from this LookupV2 volume input.')


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--warm01-manifest', type=Path, required=True)
    parser.add_argument('--v8-journal', type=Path, default=V8_JOURNAL)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--out-lookup-subset', type=Path)
    args = parser.parse_args()
    if args.out.exists() or (args.out_lookup_subset and args.out_lookup_subset.exists()):
        parser.error('Choose fresh output paths')
    result = build(args.warm01_manifest, args.v8_journal)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    if args.out_lookup_subset is not None:
        subset = lookup_subset(result, args.out)
        args.out_lookup_subset.write_text(json.dumps(subset, indent=2,
            allow_nan=False) + '\n')
    print(json.dumps({'complete_cases': result['complete_cases'],
                      'actual_integrated_fit_tests': result['actual_integrated_fit_tests'],
                      'missing_tests_by_case': result['missing_tests_by_case']}))


if __name__ == '__main__':
    main()
