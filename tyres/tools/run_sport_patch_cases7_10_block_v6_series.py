"""Journaled 60k Patch Cases7..10 after an explicit V5-to-V6 migration.

Only Case7/Test0 starts from the real V5 30000-step checkpoint. Later tests
start fresh from their own genuine converged V6 predecessors. The previous
V5 journal remains an immutable source of the migration parent.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.tools.certify_sport225_patch_singleton_equivalence_v1 import validate_certificate
from tyres.tools.prepare_sport_patch_next_block_v6 import prepare as prepare_next
from tyres.tools.solve_patch_contact_bounded import sha
from tyres.tools.solve_patch_contact_fast_block_v6_bounded import solve as v6_solve


def _write(path: Path, value: dict) -> None:
    raw = (json.dumps(value, indent=2, allow_nan=False) + '\n').encode()
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_bytes(raw)
    temporary.replace(path)


def _report(path: Path, *, case: int, test: int) -> dict:
    value = json.loads(path.read_text())
    if (value.get('case'), value.get('test'), value.get('backend')) != (
            case, test, 'fast_block_v6'):
        raise ValueError('V6 case/test/backend report mismatch')
    return value


def run(*, tgm: Path, grid: Path, certificate: Path,
        initial_entry: Path, migration: Path, end_case: int,
        out_dir: Path, segment_steps: int, max_test_steps: int,
        deadline_seconds: float, max_wall_seconds: float) -> dict:
    if (not 7 <= end_case <= 10 or
            not 100 <= segment_steps <= 5000 or segment_steps % 100 or
            not 30100 <= max_test_steps <= 60000 or max_test_steps % 100 or
            not 30 <= deadline_seconds <= 600 or
            max_wall_seconds < deadline_seconds):
        raise ValueError('Bounded V6 Case7..10 series inputs required')
    cert = validate_certificate(certificate)
    initial_manifest = json.loads((initial_entry / 'manifest.json').read_text())
    migration_manifest = json.loads((migration / 'manifest.json').read_text())
    if (cert.get('certified') is not True or
            cert.get('tgm_sha256') != sha(tgm) or
            cert.get('grid_sha256') != sha(grid) or
            (initial_manifest.get('next_case'), initial_manifest.get('next_test'),
             initial_manifest.get('entry_derivation'),
             initial_manifest.get('certification_sha256')) !=
                (7, 0, 'certified_equivalence', sha(certificate)) or
            (migration_manifest.get('case'), migration_manifest.get('test'),
             migration_manifest.get('parent_steps')) != (7, 0, 30000)):
        raise ValueError('Certified Case7 entry and true V5 migration required')
    args = {'tgm': str(tgm.resolve()), 'grid': str(grid.resolve()),
        'certificate': str(certificate.resolve()),
        'initial_entry': str(initial_entry.resolve()),
        'migration': str(migration.resolve()),
        'end_case': end_case, 'segment_steps': segment_steps,
        'max_test_steps': max_test_steps,
        'deadline_seconds': deadline_seconds,
        'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
        'certificate_sha256': sha(certificate),
        'initial_entry_manifest_sha256': sha(initial_entry / 'manifest.json'),
        'migration_manifest_sha256': sha(migration / 'manifest.json'),
        'series_source_sha256': sha(Path(__file__)),
        'handoff_source_sha256': sha(
            ROOT / 'tyres/tools/prepare_sport_patch_next_block_v6.py'),
        'solver_source_sha256': sha(
            ROOT / 'tyres/tools/solve_patch_contact_fast_block_v6_bounded.py'),
        'origins': initial_manifest['input_origin']}
    journal_path = out_dir / 'journal.json'
    if journal_path.exists():
        journal = json.loads(journal_path.read_text())
        if journal.get('schema') != 1 or journal.get('args') != args:
            raise ValueError('V6 journal inputs/source identity differ')
    else:
        if out_dir.exists():
            raise FileExistsError('Fresh V6 series output folder required')
        out_dir.mkdir(parents=True)
        journal = {'schema': 1, 'args': args,
            'next_case': 7, 'next_test': 0, 'completed': [],
            'previous': None,
            'current': {'case': 7, 'test': 0,
                'entry': str(initial_entry.resolve()),
                'migration': str(migration.resolve()),
                'latest': None, 'segment': 0}}
        _write(journal_path, journal)
    began = monotonic()
    while journal['next_case'] <= end_case:
        if monotonic() - began + deadline_seconds > max_wall_seconds:
            break
        case, test = journal['next_case'], journal['next_test']
        current = journal['current']
        if current is None:
            previous = journal['previous']
            if previous is None:
                raise ValueError('Later V6 test needs genuine predecessor')
            entry = out_dir / f'case{case}-test{test}-entry-v6'
            prepare_next(
                previous_report=Path(previous['report']),
                previous_checkpoint=Path(previous['checkpoint']),
                previous_entry=Path(previous['entry']),
                tgm=tgm, grid=grid, out=entry)
            current = {'case': case, 'test': test,
                'entry': str(entry), 'migration': None,
                'latest': None, 'segment': 0}
            journal['current'] = current
            _write(journal_path, journal)
        if (current['case'], current['test']) != (case, test):
            raise ValueError('V6 journal current case/test differs')
        entry = Path(current['entry'])
        parent_migration = (Path(current['migration'])
                            if current['migration'] else None)
        while True:
            latest = current['latest']
            if latest is None:
                steps, resume = ((30000, parent_migration / 'checkpoint')
                                 if parent_migration else (0, None))
            else:
                last = _report(Path(latest['report']), case=case, test=test)
                if last['complete']:
                    break
                steps, resume = last['steps'], Path(latest['checkpoint'])
            if steps >= max_test_steps:
                raise ValueError(f'Case {case} Test {test} did not converge')
            if monotonic() - began + deadline_seconds > max_wall_seconds:
                return journal
            number = current['segment'] + 1
            stem = out_dir / f'case{case}-test{test}-v6-seg{number:02d}'
            report_path = stem.with_suffix('.json')
            checkpoint = Path(str(stem) + '.checkpoint')
            result = v6_solve(tgm=tgm, grid=grid, entry=entry,
                case=case, test=test, migration=parent_migration,
                resume=resume,
                step_limit=min(max_test_steps, steps + segment_steps),
                deadline_seconds=deadline_seconds,
                checkpoint=checkpoint)
            _write(report_path, result)
            if result['steps'] <= steps:
                raise ValueError('V6 segment made no progress')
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
        final_report = _report(Path(final['report']), case=case, test=test)
        if not final_report['complete'] or \
                final_report['stopped'] != 'converged_block':
            raise ValueError('Only genuine V6 convergence advances tests')
        journal['completed'].append({'case': case, 'test': test,
            'report': final['report'], 'checkpoint': final['checkpoint'],
            'entry': str(entry),
            'migration': str(parent_migration) if parent_migration else None,
            'controls': str(entry / 'controls.json'),
            'history': str(entry / 'history.json')})
        journal['previous'] = {'report': final['report'],
            'checkpoint': final['checkpoint'], 'entry': str(entry)}
        journal['next_case'], journal['next_test'] = (
            (case + 1, 0) if test == 9 else (case, test + 1))
        journal['current'] = None
        _write(journal_path, journal)
    return journal


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tgm', 'grid', 'certificate', 'initial-entry',
                 'migration', 'out-dir'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--end-case', type=int, default=10)
    p.add_argument('--segment-steps', type=int, default=2000)
    p.add_argument('--max-test-steps', type=int, default=60000)
    p.add_argument('--deadline-seconds', type=float, default=300.)
    p.add_argument('--max-wall-seconds', type=float, default=3600.)
    a = p.parse_args()
    result = run(tgm=a.tgm, grid=a.grid,
        certificate=a.certificate, initial_entry=a.initial_entry,
        migration=a.migration, end_case=a.end_case,
        out_dir=a.out_dir, segment_steps=a.segment_steps,
        max_test_steps=a.max_test_steps,
        deadline_seconds=a.deadline_seconds,
        max_wall_seconds=a.max_wall_seconds)
    print(json.dumps({'completed': [(x['case'], x['test'])
        for x in result['completed']], 'next_case': result['next_case'],
        'next_test': result['next_test']}))


if __name__ == '__main__':
    main()
