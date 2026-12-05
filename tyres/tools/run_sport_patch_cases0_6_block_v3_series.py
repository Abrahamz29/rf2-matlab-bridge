"""Journaled Patch cases 0..6 with an explicit initial test offset.

Each case and test inherits the preceding source controller/history, while
every contact solve starts with fresh TGM geometry and zero dynamics. Ancestry
labels are copied from the predecessor and may never be promoted here.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.tools.prepare_sport_patch_next_block_v3 import prepare as prepare_next
from tyres.tools.solve_patch_contact_bounded import sha, solve as batch_solve
from tyres.tools.solve_patch_contact_fast_bounded import solve as fast_solve
from tyres.tools.solve_patch_contact_fast_block_v3_bounded import solve as block_solve


def _write(path: Path, value: dict) -> None:
    raw = (json.dumps(value, indent=2, allow_nan=False) + '\n').encode()
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_bytes(raw)
    temporary.replace(path)


def _report(path: Path, *, case: int, test: int, backend: str) -> dict:
    value = json.loads(path.read_text())
    if (value.get('case'), value.get('test'), value.get('backend')) != (
            case, test, backend):
        raise ValueError('Case/test/backend report mismatch')
    return value


def run(*, tgm: Path, grid: Path, previous_report: Path,
        previous_checkpoint: Path, previous_parent_batch: Path,
        previous_controls: Path, previous_history: Path,
        previous_migration_parent_fast: Path | None,
        start_case: int, start_test: int, end_case: int, out_dir: Path,
        segment_steps: int, max_test_steps: int,
        deadline_seconds: float, max_wall_seconds: float) -> dict:
    if (not 0 <= start_case <= end_case <= 6 or
            not 0 <= start_test <= 9 or
            not 100 <= segment_steps <= 5000 or segment_steps % 100 or
            not 100 <= max_test_steps <= 30000 or max_test_steps % 100 or
            not 30 <= deadline_seconds <= 600 or
            max_wall_seconds < deadline_seconds):
        raise ValueError('Bounded cases, steps and deadlines required')
    prior = json.loads(previous_report.read_text())
    predecessor = ((start_case - 1, 9) if start_test == 0
                   else (start_case, start_test - 1))
    if start_case == 0 and start_test == 0:
        raise ValueError('Fresh Case0/Test0 has no predecessor handoff')
    if (prior.get('case'), prior.get('test')) != predecessor or \
            prior.get('backend') not in ('fast', 'fast_block_v3'):
        raise ValueError('Completed immediate predecessor Fast/Block report required')
    origins = {key: prior['provenance'][key] for key in
               ('grid_origin', 'controls_origin', 'history_origin')}
    if (prior.get('complete') is not True or
            prior.get('stopped') != 'converged_block' or
            not all(value == 'source_native_seeded' for value in origins.values())):
        raise ValueError('Completed native-seeded predecessor case test9 required')
    args = {'tgm': str(tgm.resolve()), 'grid': str(grid.resolve()),
            'previous_report': str(previous_report.resolve()),
            'previous_checkpoint': str(previous_checkpoint.resolve()),
            'previous_parent_batch': str(previous_parent_batch.resolve()),
            'previous_controls': str(previous_controls.resolve()),
            'previous_history': str(previous_history.resolve()),
            'previous_migration_parent_fast': (str(previous_migration_parent_fast.resolve())
                if previous_migration_parent_fast else None),
            'start_case': start_case, 'start_test': start_test,
            'end_case': end_case,
            'segment_steps': segment_steps, 'max_test_steps': max_test_steps,
            'deadline_seconds': deadline_seconds,
            'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
            'initial_previous_report_sha256': sha(previous_report),
            'initial_previous_checkpoint_manifest_sha256':
                sha(previous_checkpoint / 'manifest.json'),
            'series_source_sha256': sha(Path(__file__)),
            'next_producer_sha256': sha(ROOT / 'tyres/tools/prepare_sport_patch_next_block_v3.py'),
            'block_solver_sha256': sha(ROOT / 'tyres/tools/solve_patch_contact_fast_block_v3_bounded.py'),
            'origins': origins}
    journal_path = out_dir / 'journal.json'
    if journal_path.exists():
        journal = json.loads(journal_path.read_text())
        if journal.get('schema') != 1 or journal.get('args') != args:
            raise ValueError('Series journal input/source identity differs')
    else:
        if out_dir.exists():
            raise FileExistsError('Fresh output folder or existing journal required')
        out_dir.mkdir(parents=True)
        journal = {'schema': 1, 'args': args, 'next_case': start_case,
                   'next_test': start_test, 'completed': [],
                   'previous': {'report': str(previous_report.resolve()),
                                'checkpoint': str(previous_checkpoint.resolve()),
                                'parent_batch': str(previous_parent_batch.resolve()),
                                'controls': str(previous_controls.resolve()),
                                'history': str(previous_history.resolve()),
                                'migration_fast': (str(previous_migration_parent_fast.resolve())
                                    if previous_migration_parent_fast else None)},
                   'current': None}
        _write(journal_path, journal)
    began = monotonic()
    while journal['next_case'] <= end_case:
        if monotonic() - began + deadline_seconds > max_wall_seconds:
            break
        case, test = journal['next_case'], journal['next_test']
        previous = {key: Path(value) if value else None
                    for key, value in journal['previous'].items()}
        current = journal['current']
        if current is None:
            entry = out_dir / f'case{case}-test{test}-entry'
            prepare_next(previous_report=previous['report'],
                    previous_checkpoint=previous['checkpoint'],
                    parent_batch_checkpoint=previous['parent_batch'],
                    migration_parent_fast=previous['migration_fast'],
                    tgm=tgm, grid=grid, controls=previous['controls'],
                    history_file=previous['history'], out=entry)
            current = {'case': case, 'test': test, 'entry': str(entry),
                       'anchor': None, 'migration_fast': None,
                       'latest': None, 'segment': 0}
            journal['current'] = current
            _write(journal_path, journal)
        if current['case'] != case or current['test'] != test:
            raise ValueError('Series current case/test differs')
        entry = Path(current['entry'])
        controls, history = entry / 'controls.json', entry / 'history.json'
        if current['anchor'] is None:
            stem = out_dir / f'case{case}-test{test}-batch-anchor100'
            anchor_report = stem.with_suffix('.json')
            anchor_checkpoint = Path(str(stem) + '.checkpoint')
            result = batch_solve(
                tgm=tgm, grid=grid, controls=controls, history_file=history,
                grid_origin=origins['grid_origin'],
                controls_origin=origins['controls_origin'],
                history_origin=origins['history_origin'],
                case=case, test=test, step_limit=100,
                deadline_seconds=deadline_seconds,
                resume=None, checkpoint=anchor_checkpoint,
                backend='batch', getters_per_block=2)
            _write(anchor_report, result)
            if result['steps'] != 100 or result['complete']:
                raise ValueError('Expected full nonterminal Batch anchor')
            current['anchor'] = {'report': str(anchor_report),
                                 'checkpoint': str(anchor_checkpoint)}
            _write(journal_path, journal)
        anchor = Path(current['anchor']['checkpoint'])
        if current['migration_fast'] is None:
            stem = out_dir / f'case{case}-test{test}-fast-migration200'
            fast_report = stem.with_suffix('.json')
            fast_checkpoint = Path(str(stem) + '.checkpoint')
            fast_result = fast_solve(
                tgm=tgm, grid=grid, controls=controls, history_file=history,
                grid_origin=origins['grid_origin'],
                controls_origin=origins['controls_origin'],
                history_origin=origins['history_origin'],
                case=case, test=test, parent_batch_checkpoint=anchor,
                resume_fast=None, step_limit=200,
                deadline_seconds=deadline_seconds,
                checkpoint=fast_checkpoint, getters_per_block=2)
            _write(fast_report, fast_result)
            if fast_result['steps'] != 200 or fast_result['complete']:
                raise ValueError('Expected nonterminal Fast migration anchor200')
            current['migration_fast'] = {'report': str(fast_report),
                                         'checkpoint': str(fast_checkpoint)}
            _write(journal_path, journal)
        migration_fast = Path(current['migration_fast']['checkpoint'])
        while True:
            latest = current['latest']
            if latest is None:
                steps, resume = 200, None
            else:
                last = _report(Path(latest['report']),
                               case=case, test=test, backend='fast_block_v3')
                if last['complete']:
                    break
                steps, resume = last['steps'], Path(latest['checkpoint'])
            if steps >= max_test_steps:
                raise ValueError(f'Case {case} test {test} did not converge')
            if monotonic() - began + deadline_seconds > max_wall_seconds:
                return journal
            number = current['segment'] + 1
            stem = out_dir / f'case{case}-test{test}-block-v3-seg{number:02d}'
            report_path = stem.with_suffix('.json')
            checkpoint = Path(str(stem) + '.checkpoint')
            result = block_solve(
                tgm=tgm, grid=grid, controls=controls, history_file=history,
                grid_origin=origins['grid_origin'],
                controls_origin=origins['controls_origin'],
                history_origin=origins['history_origin'],
                case=case, test=test, parent_batch_checkpoint=anchor,
                migration_parent_fast=migration_fast, resume_block=resume,
                step_limit=min(max_test_steps, steps + segment_steps),
                deadline_seconds=deadline_seconds, checkpoint=checkpoint,
                getters_per_block=2)
            _write(report_path, result)
            if result['steps'] <= steps:
                raise ValueError('Block segment made no progress')
            current['segment'] = number
            current['latest'] = {'report': str(report_path),
                                 'checkpoint': str(checkpoint)}
            _write(journal_path, journal)
            print(json.dumps({'case': case, 'test': test,
                              'steps': result['steps'],
                              'residual_n': result['combined_error_n'],
                              'complete': result['complete']}), flush=True)
            if result['complete']:
                break
        final = current['latest']
        final_report = _report(Path(final['report']),
                               case=case, test=test, backend='fast_block_v3')
        if not final_report['complete'] or final_report['stopped'] != 'converged_block':
            raise ValueError('Only genuine converged blocks may advance tests')
        journal['completed'].append({'case': case, 'test': test,
                                     'report': final['report'],
                                     'checkpoint': final['checkpoint'],
                                     'parent_batch': str(anchor),
                                     'migration_fast': str(migration_fast),
                                     'controls': str(controls),
                                     'history': str(history)})
        journal['previous'] = {'report': final['report'],
                               'checkpoint': final['checkpoint'],
                               'parent_batch': str(anchor),
                               'migration_fast': str(migration_fast),
                               'controls': str(controls),
                               'history': str(history)}
        journal['next_case'], journal['next_test'] = (
            (case + 1, 0) if test == 9 else (case, test + 1))
        journal['current'] = None
        _write(journal_path, journal)
    return journal


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('tgm', 'grid', 'previous-report', 'previous-checkpoint',
                 'previous-parent-batch', 'previous-controls',
                 'previous-history', 'out-dir'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--previous-migration-parent-fast', type=Path)
    parser.add_argument('--start-case', type=int, default=0)
    parser.add_argument('--start-test', type=int, default=7)
    parser.add_argument('--end-case', type=int, default=6)
    parser.add_argument('--segment-steps', type=int, default=2000)
    parser.add_argument('--max-test-steps', type=int, default=30000)
    parser.add_argument('--deadline-seconds', type=float, default=300)
    parser.add_argument('--max-wall-seconds', type=float, default=43200)
    a = parser.parse_args()
    result = run(
        tgm=a.tgm, grid=a.grid, previous_report=a.previous_report,
        previous_checkpoint=a.previous_checkpoint,
        previous_parent_batch=a.previous_parent_batch,
        previous_controls=a.previous_controls,
        previous_history=a.previous_history,
        previous_migration_parent_fast=a.previous_migration_parent_fast,
        start_case=a.start_case, start_test=a.start_test,
        end_case=a.end_case, out_dir=a.out_dir,
        segment_steps=a.segment_steps, max_test_steps=a.max_test_steps,
        deadline_seconds=a.deadline_seconds,
        max_wall_seconds=a.max_wall_seconds)
    print(json.dumps({'completed': [(item['case'], item['test'])
                                    for item in result['completed']],
                      'next_case': result['next_case'],
                      'next_test': result['next_test']}), flush=True)


if __name__ == '__main__':
    main()
