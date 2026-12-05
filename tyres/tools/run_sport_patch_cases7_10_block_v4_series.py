"""Journaled native-order fixed-force Patch Cases7..10 with V4 source seeds."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.tools.prepare_sport_patch_next_block_v4 import prepare as prepare_next
from tyres.tools.solve_patch_contact_bounded import sha
from tyres.tools.solve_patch_contact_fast_block_v4_bounded import solve as v4_solve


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
        previous_checkpoint: Path, previous_entry: Path | None,
        previous_parent_batch: Path | None,
        previous_migration_fast: Path | None,
        previous_controls: Path, previous_history: Path,
        start_case: int, start_test: int, end_case: int, out_dir: Path,
        segment_steps: int, max_test_steps: int,
        deadline_seconds: float, max_wall_seconds: float) -> dict:
    if (not 7 <= start_case <= end_case <= 10 or
            not 0 <= start_test <= 9 or
            not 100 <= segment_steps <= 5000 or segment_steps % 100 or
            not 100 <= max_test_steps <= 30000 or max_test_steps % 100 or
            not 30 <= deadline_seconds <= 600 or
            max_wall_seconds < deadline_seconds):
        raise ValueError('Bounded Case7..10 series inputs required')
    prior = json.loads(previous_report.read_text())
    predecessor = ((start_case - 1, 9) if start_test == 0
                   else (start_case, start_test - 1))
    if (prior.get('case'), prior.get('test')) != predecessor or \
            prior.get('backend') != ('fast_block_v3' if predecessor == (6, 9)
                                      else 'fast_block_v4') or \
            prior.get('complete') is not True or \
            prior.get('stopped') != 'converged_block':
        raise ValueError('Completed immediate V3/V4 predecessor required')
    origins = {key: prior['provenance'][key] for key in
               ('grid_origin', 'controls_origin', 'history_origin')}
    if any(value not in ('source', 'native', 'source_native_seeded')
           for value in origins.values()):
        raise ValueError('Explicit predecessor ancestry required')
    if predecessor == (6, 9) and (
            previous_parent_batch is None or previous_migration_fast is None):
        raise ValueError('Case6/Test9 needs Batch and Fast migration parents')
    if predecessor != (6, 9) and previous_entry is None:
        raise ValueError('V4 predecessor entry path required')
    args = {'tgm': str(tgm.resolve()), 'grid': str(grid.resolve()),
        'previous_report': str(previous_report.resolve()),
        'previous_checkpoint': str(previous_checkpoint.resolve()),
        'previous_entry': str(previous_entry.resolve()) if previous_entry else None,
        'previous_parent_batch': (str(previous_parent_batch.resolve())
                                  if previous_parent_batch else None),
        'previous_migration_fast': (str(previous_migration_fast.resolve())
                                    if previous_migration_fast else None),
        'previous_controls': str(previous_controls.resolve()),
        'previous_history': str(previous_history.resolve()),
        'start_case': start_case, 'start_test': start_test,
        'end_case': end_case, 'segment_steps': segment_steps,
        'max_test_steps': max_test_steps,
        'deadline_seconds': deadline_seconds,
        'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
        'initial_previous_report_sha256': sha(previous_report),
        'initial_previous_checkpoint_manifest_sha256':
            sha(previous_checkpoint / 'manifest.json'),
        'initial_previous_controls_sha256': sha(previous_controls),
        'initial_previous_history_sha256': sha(previous_history),
        'series_source_sha256': sha(Path(__file__)),
        'handoff_source_sha256': sha(
            ROOT / 'tyres/tools/prepare_sport_patch_next_block_v4.py'),
        'solver_source_sha256': sha(
            ROOT / 'tyres/tools/solve_patch_contact_fast_block_v4_bounded.py'),
        'origins': origins}
    journal_path = out_dir / 'journal.json'
    if journal_path.exists():
        journal = json.loads(journal_path.read_text())
        if journal.get('schema') != 1 or journal.get('args') != args:
            raise ValueError('V4 journal inputs/source identity differ')
    else:
        if out_dir.exists():
            raise FileExistsError('Fresh V4 series output folder required')
        out_dir.mkdir(parents=True)
        journal = {'schema': 1, 'args': args,
            'next_case': start_case, 'next_test': start_test,
            'completed': [],
            'previous': {'report': str(previous_report.resolve()),
                'checkpoint': str(previous_checkpoint.resolve()),
                'entry': str(previous_entry.resolve()) if previous_entry else None,
                'parent_batch': (str(previous_parent_batch.resolve())
                                 if previous_parent_batch else None),
                'migration_fast': (str(previous_migration_fast.resolve())
                                   if previous_migration_fast else None),
                'controls': str(previous_controls.resolve()),
                'history': str(previous_history.resolve())},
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
            entry = out_dir / f'case{case}-test{test}-entry-v4'
            prepare_next(previous_report=previous['report'],
                previous_checkpoint=previous['checkpoint'],
                previous_entry=previous['entry'],
                previous_parent_batch=previous['parent_batch'],
                previous_migration_fast=previous['migration_fast'],
                tgm=tgm, grid=grid, controls=previous['controls'],
                history_file=previous['history'], out=entry)
            current = {'case': case, 'test': test,
                       'entry': str(entry), 'latest': None, 'segment': 0}
            journal['current'] = current
            _write(journal_path, journal)
        if (current['case'], current['test']) != (case, test):
            raise ValueError('V4 journal current case/test differs')
        entry = Path(current['entry'])
        while True:
            latest = current['latest']
            if latest is None:
                steps, resume = 0, None
            else:
                last = _report(Path(latest['report']),
                               case=case, test=test,
                               backend='fast_block_v4')
                if last['complete']:
                    break
                steps, resume = last['steps'], Path(latest['checkpoint'])
            if steps >= max_test_steps:
                raise ValueError(f'Case {case} Test {test} did not converge')
            if monotonic() - began + deadline_seconds > max_wall_seconds:
                return journal
            number = current['segment'] + 1
            stem = out_dir / f'case{case}-test{test}-v4-seg{number:02d}'
            report_path = stem.with_suffix('.json')
            checkpoint = Path(str(stem) + '.checkpoint')
            result = v4_solve(tgm=tgm, grid=grid, entry=entry,
                case=case, test=test, resume=resume,
                step_limit=min(max_test_steps, steps + segment_steps),
                deadline_seconds=deadline_seconds,
                checkpoint=checkpoint)
            _write(report_path, result)
            if result['steps'] <= steps:
                raise ValueError('V4 segment made no progress')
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
                               case=case, test=test,
                               backend='fast_block_v4')
        if not final_report['complete'] or \
                final_report['stopped'] != 'converged_block':
            raise ValueError('Only genuine V4 convergence advances tests')
        journal['completed'].append({'case': case, 'test': test,
            'report': final['report'], 'checkpoint': final['checkpoint'],
            'entry': str(entry), 'controls': str(entry / 'controls.json'),
            'history': str(entry / 'history.json')})
        journal['previous'] = {'report': final['report'],
            'checkpoint': final['checkpoint'], 'entry': str(entry),
            'parent_batch': None, 'migration_fast': None,
            'controls': str(entry / 'controls.json'),
            'history': str(entry / 'history.json')}
        journal['next_case'], journal['next_test'] = (
            (case + 1, 0) if test == 9 else (case, test + 1))
        journal['current'] = None
        _write(journal_path, journal)
    return journal


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tgm', 'grid', 'previous-report',
                 'previous-checkpoint', 'previous-controls',
                 'previous-history', 'out-dir'):
        p.add_argument('--' + name, type=Path, required=True)
    for name in ('previous-entry', 'previous-parent-batch',
                 'previous-migration-fast'):
        p.add_argument('--' + name, type=Path)
    p.add_argument('--start-case', type=int, default=7)
    p.add_argument('--start-test', type=int, default=0)
    p.add_argument('--end-case', type=int, default=10)
    p.add_argument('--segment-steps', type=int, default=2000)
    p.add_argument('--max-test-steps', type=int, default=30000)
    p.add_argument('--deadline-seconds', type=float, default=300.)
    p.add_argument('--max-wall-seconds', type=float, default=43200.)
    a = p.parse_args()
    result = run(tgm=a.tgm, grid=a.grid,
        previous_report=a.previous_report,
        previous_checkpoint=a.previous_checkpoint,
        previous_entry=a.previous_entry,
        previous_parent_batch=a.previous_parent_batch,
        previous_migration_fast=a.previous_migration_fast,
        previous_controls=a.previous_controls,
        previous_history=a.previous_history,
        start_case=a.start_case, start_test=a.start_test,
        end_case=a.end_case, out_dir=a.out_dir,
        segment_steps=a.segment_steps, max_test_steps=a.max_test_steps,
        deadline_seconds=a.deadline_seconds,
        max_wall_seconds=a.max_wall_seconds)
    print(json.dumps({'completed': [(x['case'], x['test'])
                                    for x in result['completed']],
                      'next_case': result['next_case'],
                      'next_test': result['next_test']}), flush=True)


if __name__ == '__main__':
    main()
