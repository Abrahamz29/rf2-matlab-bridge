"""Isolated native-order Case7/Test2 predictor-position probe.

Test2 starts at latest*2.0-previous for each position coordinate, using the
genuine Warm-Test1 endpoint and genuine V6-Test0 endpoint.  Other mesh fields
are freshly constructed; controller/history come from Warm-Test1.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_fast_patch_block_v6 import FastPatchBlockV6
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint_v6 import load, save
from tyres.tools.probe_sport_patch_warm_start_v1 import _admit as admit_warm_test1
from tyres.tools.solve_patch_contact_bounded import _provenance, _records, sha
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs


def _warm_parent(*, tgm: Path, grid: Path, warm_entry: Path,
                 warm_report_path: Path, warm_checkpoint: Path):
    (prepared, test0_position_state, _, _, _, _, warm_provenance,
     _) = admit_warm_test1(tgm=tgm, grid=grid, entry=warm_entry)
    report = json.loads(warm_report_path.read_text())
    if (report.get('backend') != 'warm_patch_probe_v1' or
            report.get('case') != 7 or report.get('test') != 1 or
            report.get('complete') is not True or
            report.get('stopped') != 'converged_block' or
            report.get('provenance') != warm_provenance or
            warm_report_path.with_suffix('.checkpoint').resolve() !=
                warm_checkpoint.resolve()):
        raise ValueError('Converged genuine Warm-Test1 parent required')
    state, _, history, steps = load(warm_checkpoint,
        test0_position_state, expected_provenance=warm_provenance)
    metric = completion_metric(state.forces,
        total_mass=native_total_mass(state.masses),
        full_state_count=len(state.positions), axisymmetric=False)
    if (not metric.complete or steps != report['steps'] or steps % 100 or
            metric.combined_error != report['combined_error_n'] or
            metric.threshold != report['threshold_n']):
        raise ValueError('Warm-Test1 physical completion differs')
    return state, test0_position_state.positions, history, report


def prepare(*, tgm: Path, grid: Path, warm_entry: Path,
            warm_report: Path, warm_checkpoint: Path, out: Path) -> dict:
    if out.exists():
        raise FileExistsError('Fresh predictor probe entry required')
    state, test0_positions, history, warm = _warm_parent(
        tgm=tgm, grid=grid, warm_entry=warm_entry,
        warm_report_path=warm_report, warm_checkpoint=warm_checkpoint)
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(grid, counts=tuple(map(len, axes)),
                           nodes=len(geometry_from_tgm(model)))
    old_base, _ = _raw_inputs(warm_entry / 'controls.json',
                               warm_entry / 'history.json')
    controls = {**old_base, 'ramp': state.ramp, 'damping': state.damping}
    fresh, settings, _ = prepare_fixed_force_patch_source_test(
        model, controls, structural_records=records, case=7, test=2,
        normal=(0., 1., 0.))
    if (len(state.positions) != len(test0_positions) or
            len(test0_positions) != len(fresh.state.positions) or
            fresh.state.step_counter != 0xffffffff):
        raise ValueError('Test2 fresh reset/position dimensions differ')
    control_bytes = (json.dumps(controls, indent=2, allow_nan=False) + '\n').encode()
    history_bytes = (json.dumps(vars(history), indent=2,
                                allow_nan=False) + '\n').encode()
    original_entry = json.loads((warm_entry / 'manifest.json').read_text())
    result = {'schema': 1,
        'entry_derivation': 'isolated_test2_predictor_probe',
        'case': 7, 'test': 2,
        'warm_parent_report': str(warm_report.resolve()),
        'warm_parent_checkpoint': str(warm_checkpoint.resolve()),
        'warm_parent_entry': str(warm_entry.resolve()),
        'warm_parent_report_sha256': sha(warm_report),
        'warm_parent_checkpoint_manifest_sha256':
            sha(warm_checkpoint / 'manifest.json'),
        'warm_parent_entry_manifest_sha256':
            sha(warm_entry / 'manifest.json'),
        'test0_report': original_entry['previous_report'],
        'test0_checkpoint': original_entry['previous_checkpoint'],
        'test0_report_sha256': original_entry['previous_report_sha256'],
        'test0_checkpoint_manifest_sha256':
            original_entry['previous_checkpoint_manifest_sha256'],
        'certificate_path': original_entry['certificate_path'],
        'certification_sha256': original_entry['certification_sha256'],
        'input_origin': original_entry['input_origin'],
        'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
        'controls_sha256': sha_bytes(control_bytes),
        'history_sha256': sha_bytes(history_bytes),
        'plane_offset_m': settings['plane_offset'],
        'position_count': len(state.positions),
        'position_rule': 'latest_times_2_minus_previous_per_coordinate',
        'producer_sha256': sha(Path(__file__))}
    out.mkdir(parents=True)
    (out / 'controls.json').write_bytes(control_bytes)
    (out / 'history.json').write_bytes(history_bytes)
    (out / 'manifest.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def sha_bytes(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def _admit(*, tgm: Path, grid: Path, entry: Path):
    manifest_path = entry / 'manifest.json'
    if manifest_path.stat().st_size > 65536:
        raise ValueError('Predictor entry too large')
    manifest = json.loads(manifest_path.read_text())
    controls_path, history_path = entry / 'controls.json', entry / 'history.json'
    warm_report = Path(manifest['warm_parent_report'])
    warm_checkpoint = Path(manifest['warm_parent_checkpoint'])
    warm_entry = Path(manifest['warm_parent_entry'])
    test0_report = Path(manifest['test0_report'])
    test0_checkpoint = Path(manifest['test0_checkpoint'])
    certificate = Path(manifest['certificate_path'])
    if (manifest.get('schema') != 1 or
            manifest.get('entry_derivation') !=
                'isolated_test2_predictor_probe' or
            (manifest.get('case'), manifest.get('test')) != (7, 2) or
            any(not path.resolve().is_relative_to(ROOT) for path in
                (warm_report, warm_checkpoint, warm_entry, test0_report,
                 test0_checkpoint, certificate)) or
            manifest.get('producer_sha256') != sha(Path(__file__)) or
            manifest.get('tgm_sha256') != sha(tgm) or
            manifest.get('grid_sha256') != sha(grid) or
            manifest.get('controls_sha256') != sha(controls_path) or
            manifest.get('history_sha256') != sha(history_path) or
            manifest.get('warm_parent_report_sha256') != sha(warm_report) or
            manifest.get('warm_parent_checkpoint_manifest_sha256') !=
                sha(warm_checkpoint / 'manifest.json') or
            manifest.get('warm_parent_entry_manifest_sha256') !=
                sha(warm_entry / 'manifest.json') or
            manifest.get('test0_report_sha256') != sha(test0_report) or
            manifest.get('test0_checkpoint_manifest_sha256') !=
                sha(test0_checkpoint / 'manifest.json') or
            manifest.get('certification_sha256') != sha(certificate) or
            manifest.get('position_rule') !=
                'latest_times_2_minus_previous_per_coordinate' or
            manifest.get('input_origin') != {
                'grid_origin': 'source_native_seeded',
                'controls_origin': 'source_native_seeded',
                'history_origin': 'source_native_seeded'}):
        raise ValueError('Predictor probe entry identity differs')
    parent, previous_positions, parent_history, report = _warm_parent(
        tgm=tgm, grid=grid, warm_entry=warm_entry,
        warm_report_path=warm_report, warm_checkpoint=warm_checkpoint)
    prior_entry = json.loads((warm_entry / 'manifest.json').read_text())
    if (manifest['test0_report'] != prior_entry['previous_report'] or
            manifest['test0_checkpoint'] !=
                prior_entry['previous_checkpoint']):
        raise ValueError('Predictor previous-previous lineage differs')
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, grid_kind = _records(grid, counts=tuple(map(len, axes)),
                                   nodes=len(geometry_from_tgm(model)))
    controls, history = _raw_inputs(controls_path, history_path)
    if (history != parent_history or controls['ramp'] != parent.ramp or
            controls['damping'] != parent.damping):
        raise ValueError('Predictor inherited controller/history differs')
    prepared, settings, sweep = prepare_fixed_force_patch_source_test(
        model, controls, structural_records=records, case=7, test=2,
        normal=(0., 1., 0.))
    if (manifest.get('plane_offset_m') != settings['plane_offset'] or
            manifest.get('position_count') != len(parent.positions) or
            len(previous_positions) != len(parent.positions) or
            len(prepared.state.positions) != len(parent.positions) or
            prepared.state.step_counter != 0xffffffff or
            any(any(x != 0. for x in row) for row in
                (*prepared.state.forces, *prepared.state.velocities))):
        raise ValueError('Predictor fresh dynamics/dimensions differ')
    positions = tuple(tuple(a * 2.0 - b for a, b in zip(latest, previous))
        for latest, previous in zip(parent.positions, previous_positions))
    state = replace(prepared.state, positions=positions)
    origins = manifest['input_origin']
    base = _provenance(tgm, grid, controls_path, history_path,
        grid_origin=origins['grid_origin'],
        controls_origin=origins['controls_origin'],
        history_origin=origins['history_origin'], case=7, test=2,
        plane_offset_m=settings['plane_offset'], backend='python',
        getters_per_block=2)
    warm_provenance = report['provenance']
    own = 'tyres/tools/probe_sport_patch_predictor_test2_v1.py'
    native = ROOT / 'tyres/output/reconstruction/native'
    provenance = {**base, 'backend': 'warm_patch_predictor_probe_v1',
        'source_files': {**base['source_files'],
            **warm_provenance['source_files'], own: sha(ROOT / own)},
        'binary_sha256': {name: sha(native / name)
            for name in warm_provenance['binary_sha256']},
        'fast_build_sha256': warm_provenance['fast_build_sha256'],
        'block_build_sha256': warm_provenance['block_build_sha256'],
        'entry_manifest_sha256': sha(manifest_path),
        'entry_derivation': 'isolated_test2_predictor_probe',
        'certification_sha256': manifest['certification_sha256'],
        'warm_parent_report_sha256': manifest['warm_parent_report_sha256'],
        'warm_parent_checkpoint_manifest_sha256':
            manifest['warm_parent_checkpoint_manifest_sha256'],
        'test0_report_sha256': manifest['test0_report_sha256'],
        'test0_checkpoint_manifest_sha256':
            manifest['test0_checkpoint_manifest_sha256'],
        'position_rule': manifest['position_rule']}
    return prepared, state, settings, sweep, grid_kind, history, provenance


def solve(*, tgm: Path, grid: Path, entry: Path, resume: Path | None,
          step_limit: int, deadline_seconds: float, checkpoint: Path) -> dict:
    if not 1 <= step_limit <= 60000 or not 1 <= deadline_seconds <= 600:
        raise ValueError('Bounded 60k predictor probe required')
    prepared, predicted, settings, sweep, grid_kind, history, provenance = \
        _admit(tgm=tgm, grid=grid, entry=entry)
    if resume is None:
        state, contact, steps = predicted, prepared.plane_magnitudes, 0
    else:
        state, contact, history, steps = load(
            resume, predicted, expected_provenance=provenance)
    if step_limit <= steps:
        raise ValueError('Probe step limit must advance state')
    native = ROOT / 'tyres/output/reconstruction/native'
    inputs = {**prepared.assembly_inputs,
        'stage_kernel': NativeQsaStages(native / 'rf2_qsa_stages.dll'),
        'bulk_batch_kernel': NativeBulkBatch(native / 'rf2_bulk_batch.dll')}
    fast = FastQsaBackend(native / 'rf2_qsa_fast.dll',
                          state=state, assembly_inputs=inputs)
    block = FastPatchBlockV6(fast=fast,
        block_dll=native / 'rf2_qsa_fast_block_v4.dll')
    began = monotonic()
    initial_steps = steps
    getter_calls = 0
    completion = None
    stopped = 'step_limit'
    while steps < step_limit:
        if steps > initial_steps and monotonic() - began >= deadline_seconds:
            stopped = 'wall_time_limit'
            break
        progress = block.advance(state, contact, history,
            assembly_inputs=inputs, gas=prepared.gas,
            step_factor=settings['step_factor'],
            time_scale_s=settings['time_scale_s'],
            goal_load_n=settings['goal_load_n'], steps_done=steps,
            step_limit=min(steps + 100, step_limit),
            getters_per_block=2)
        state, contact, history, steps = (progress.state, progress.contact,
                                          progress.history, progress.steps)
        getter_calls += progress.getter_calls
        if progress.completion is not None:
            completion = progress.completion
        if progress.stopped == 'converged_block':
            stopped = progress.stopped
            break
    if steps <= initial_steps:
        raise ValueError('Probe deadline before first block')
    final = replace(progress, completion=completion,
                    stopped=stopped, getter_calls=getter_calls)
    save(checkpoint, final, provenance=provenance)
    return {'case': 7, 'test': 2, 'steps': steps,
        'grid_kind': grid_kind, 'backend': 'warm_patch_predictor_probe_v1',
        'getters_per_block': 2, 'getter_calls_this_segment': getter_calls,
        'stopped': stopped, 'completion_checked': completion is not None,
        'complete': bool(completion and completion.complete),
        'combined_error_n': completion.combined_error if completion else None,
        'threshold_n': completion.threshold if completion else None,
        'plane_offset_m': settings['plane_offset'],
        'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
        'initial_patch_force_n': list(prepared.state.patch_force),
        'warm_start_rule': provenance['position_rule'],
        'provenance': provenance, 'source_only': False}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='operation', required=True)
    prep = sub.add_parser('prepare')
    for name in ('tgm', 'grid', 'warm-entry', 'warm-report',
                 'warm-checkpoint', 'out'):
        prep.add_argument('--' + name, type=Path, required=True)
    run = sub.add_parser('solve')
    for name in ('tgm', 'grid', 'entry', 'checkpoint', 'out'):
        run.add_argument('--' + name, type=Path, required=True)
    run.add_argument('--resume', type=Path)
    run.add_argument('--step-limit', type=int, required=True)
    run.add_argument('--deadline-seconds', type=float, default=300.)
    a = p.parse_args()
    if a.operation == 'prepare':
        result = prepare(tgm=a.tgm, grid=a.grid, warm_entry=a.warm_entry,
            warm_report=a.warm_report, warm_checkpoint=a.warm_checkpoint,
            out=a.out)
        print(json.dumps({'entry_derivation': result['entry_derivation'],
                          'position_count': result['position_count']}))
    else:
        if a.out.exists() or a.checkpoint.exists():
            p.error('Fresh predictor report/checkpoint required')
        result = solve(tgm=a.tgm, grid=a.grid, entry=a.entry,
            resume=a.resume, step_limit=a.step_limit,
            deadline_seconds=a.deadline_seconds, checkpoint=a.checkpoint)
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
        print(json.dumps({key: result[key] for key in
            ('case', 'test', 'steps', 'stopped', 'complete')}))


if __name__ == '__main__':
    main()
