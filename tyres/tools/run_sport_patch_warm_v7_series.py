"""Bounded, resumable native-order warm Patch series from a reviewed entry.

Each completed test is recomputed from its checkpoint before journal
advancement. Case0/Test0 remains an explicit genuine legacy parent; virtual
singleton cases are never written as integrated tests by this runner.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.build_sport225_source_lookup_precursor import rim_volume_from_tgm
from tyres.tools.build_sport225_source_patch_volume import source_sample
from tyres.tools.prepare_sport_patch_next_warm_v7 import prepare as prepare_next
from tyres.tools.solve_patch_contact_bounded import sha
from tyres.tools.solve_patch_contact_warm_v7_bounded import solve as v7_solve


def _write(path: Path, value: dict) -> None:
    raw = (json.dumps(value, indent=2, allow_nan=False) + '\n').encode()
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_bytes(raw)
    temporary.replace(path)


def _report(path: Path, *, case: int, test: int) -> dict:
    value = json.loads(path.read_text())
    if (value.get('case'), value.get('test'), value.get('backend')) != (
            case, test, 'fast_block_v7_warm'):
        raise ValueError('V7 warm report case/test/backend differs')
    return value


def run(*, tgm: Path, grid: Path, initial_entry: Path,
        end_case: int, out_dir: Path, segment_steps: int,
        max_test_steps: int, deadline_seconds: float,
        max_wall_seconds: float) -> dict:
    if (not 100 <= segment_steps <= 5000 or segment_steps % 100 or
            not 100 <= max_test_steps <= 60000 or max_test_steps % 100 or
            not 30 <= deadline_seconds <= 600 or
            max_wall_seconds < deadline_seconds):
        raise ValueError('Bounded V7 warm series limits required')
    initial_manifest = json.loads((initial_entry / 'manifest.json').read_text())
    start_case = initial_manifest.get('next_case')
    start_test = initial_manifest.get('next_test')
    derivation = initial_manifest.get('entry_derivation')
    if (type(start_case) is not int or type(start_test) is not int or
            not 0 <= start_case <= end_case <= 10 or
            start_test not in range(10) or
            (start_case, start_test, derivation) not in (
                (0, 1, 'real_legacy_predecessor'),
                (7, 0, 'certified_equivalence_v7_warm')) or
            initial_manifest.get('tgm_sha256') != sha(tgm) or
            initial_manifest.get('grid_sha256') != sha(grid)):
        raise ValueError('Reviewed V7 Case0/T1 or certified Case7/T0 entry required')
    model = load_tgm(tgm).require_valid()
    inner_x = tuple(node.inner[0] for node in geometry_from_tgm(model))
    rim = rim_volume_from_tgm(model)
    args = {'tgm': str(tgm.resolve()), 'grid': str(grid.resolve()),
        'initial_entry': str(initial_entry.resolve()),
        'start_case': start_case, 'start_test': start_test,
        'end_case': end_case, 'segment_steps': segment_steps,
        'max_test_steps': max_test_steps,
        'deadline_seconds': deadline_seconds,
        'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
        'initial_entry_manifest_sha256': sha(initial_entry / 'manifest.json'),
        'initial_positions_sha256': sha(initial_entry / 'positions.f64le'),
        'series_source_sha256': sha(Path(__file__)),
        'handoff_source_sha256': sha(
            ROOT / 'tyres/tools/prepare_sport_patch_next_warm_v7.py'),
        'solver_source_sha256': sha(
            ROOT / 'tyres/tools/solve_patch_contact_warm_v7_bounded.py'),
        'selector_source_sha256': sha(
            ROOT / 'tyres/reconstruction/qsa_patch_warm_start_v1.py'),
        'origins': initial_manifest['input_origin']}
    if derivation == 'certified_equivalence_v7_warm':
        certificate = Path(initial_manifest['certificate_path'])
        args['certificate_path'] = str(certificate.resolve())
        args['certificate_sha256'] = sha(certificate)
        if args['certificate_sha256'] != initial_manifest[
                'certification_sha256']:
            raise ValueError('V7 warm certificate changed')
    journal_path = out_dir / 'journal.json'
    if journal_path.exists():
        journal = json.loads(journal_path.read_text())
        if journal.get('schema') != 1 or journal.get('args') != args:
            raise ValueError('V7 warm journal inputs/source identity differ')
    else:
        if out_dir.exists():
            raise FileExistsError('Fresh V7 warm series output directory required')
        out_dir.mkdir(parents=True)
        journal = {'schema': 1, 'args': args,
            'next_case': start_case, 'next_test': start_test,
            'completed': [], 'previous': None,
            'initial_parent': {'report': initial_manifest['previous_report'],
                'checkpoint': initial_manifest['previous_checkpoint'],
                'derivation': derivation},
            'current': {'case': start_case, 'test': start_test,
                'entry': str(initial_entry.resolve()),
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
                raise ValueError('Successor needs a genuine completed V7 parent')
            entry = out_dir / f'case{case}-test{test}-entry-v7-warm'
            prepare_next(previous_report=Path(previous['report']),
                previous_entry=Path(previous['entry']),
                legacy_seed_entry=None, tgm=tgm, grid=grid, out=entry)
            current = {'case': case, 'test': test,
                'entry': str(entry), 'latest': None, 'segment': 0}
            journal['current'] = current
            _write(journal_path, journal)
        if (current['case'], current['test']) != (case, test):
            raise ValueError('V7 warm journal current identity differs')
        entry = Path(current['entry'])
        while True:
            latest = current['latest']
            if latest is None:
                steps, resume = 0, None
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
            stem = out_dir / f'case{case}-test{test}-v7-warm-seg{number:02d}'
            report_path = stem.with_suffix('.json')
            checkpoint = Path(str(stem) + '.checkpoint')
            result = v7_solve(tgm=tgm, grid=grid, entry=entry,
                case=case, test=test, resume=resume,
                step_limit=min(max_test_steps, steps + segment_steps),
                deadline_seconds=deadline_seconds,
                checkpoint=checkpoint)
            _write(report_path, result)
            if result['steps'] <= steps:
                raise ValueError('V7 warm segment made no progress')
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
            raise ValueError('Only genuine V7 warm convergence advances tests')
        sample = source_sample(Path(final['report']), case=case, test=test,
            model=model, inner_x=inner_x, rim_volume=rim)
        if sample['steps'] != final_report['steps']:
            raise ValueError('V7 warm completion sample differs')
        journal['completed'].append({'case': case, 'test': test,
            'report': final['report'], 'checkpoint': final['checkpoint'],
            'entry': str(entry),
            'controls': str(entry / 'controls.json'),
            'history': str(entry / 'history.json'),
            'positions': str(entry / 'positions.f64le'),
            'sample_report_sha256': sample['report_sha256'],
            'sample_checkpoint_manifest_sha256':
                sample['checkpoint_manifest_sha256']})
        journal['previous'] = {'report': final['report'],
            'checkpoint': final['checkpoint'], 'entry': str(entry)}
        journal['next_case'], journal['next_test'] = (
            (case + 1, 0) if test == 9 else (case, test + 1))
        journal['current'] = None
        _write(journal_path, journal)
    return journal


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tgm', 'grid', 'initial-entry', 'out-dir'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--end-case', type=int, required=True)
    p.add_argument('--segment-steps', type=int, default=2000)
    p.add_argument('--max-test-steps', type=int, default=60000)
    p.add_argument('--deadline-seconds', type=float, default=300.)
    p.add_argument('--max-wall-seconds', type=float, default=3600.)
    a = p.parse_args()
    result = run(tgm=a.tgm, grid=a.grid,
        initial_entry=a.initial_entry, end_case=a.end_case,
        out_dir=a.out_dir, segment_steps=a.segment_steps,
        max_test_steps=a.max_test_steps,
        deadline_seconds=a.deadline_seconds,
        max_wall_seconds=a.max_wall_seconds)
    print(json.dumps({'completed': [(x['case'], x['test'])
        for x in result['completed']], 'next_case': result['next_case'],
        'next_test': result['next_test']}))


if __name__ == '__main__':
    main()
