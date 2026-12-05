"""Isolated Case7/Test1 warm-position probe using the unchanged V6 C4 kernel.

This is not a V6 successor entry: it replaces only the fresh mesh positions
with the genuine converged Test0 endpoint.  All other fresh mesh, controller,
and adaptive-history inputs stay bound to the existing V6 Test1 entry.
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
from tyres.tools.solve_patch_contact_bounded import _records, sha
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs
from tyres.tools.solve_patch_contact_fast_block_v6_bounded import v6_provenance


def _admit(*, tgm: Path, grid: Path, entry: Path):
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, grid_kind = _records(grid, counts=tuple(map(len, axes)),
                                   nodes=len(geometry_from_tgm(model)))
    manifest_path = entry / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    if (manifest.get('entry_derivation') != 'real_v6_predecessor' or
            (manifest.get('next_case'), manifest.get('next_test')) != (7, 1) or
            (manifest.get('previous_case'), manifest.get('previous_test')) !=
                (7, 0)):
        raise ValueError('Real V6 Case7/Test0 to Test1 entry required')
    base, history = _raw_inputs(entry / 'controls.json', entry / 'history.json')
    prepared, settings, sweep = prepare_fixed_force_patch_source_test(
        model, base, structural_records=records, case=7, test=1,
        normal=(0., 1., 0.))
    cold = v6_provenance(tgm=tgm, grid=grid, entry=entry, case=7, test=1,
        plane_offset_m=settings['plane_offset'], migration=None)
    parent_report_path = Path(manifest['previous_report'])
    parent_checkpoint = Path(manifest['previous_checkpoint'])
    parent_entry = Path(manifest['previous_entry'])
    parent_report = json.loads(parent_report_path.read_text())
    parent_base, _ = _raw_inputs(parent_entry / 'controls.json',
                                  parent_entry / 'history.json')
    parent_prepared, parent_settings, _ = prepare_fixed_force_patch_source_test(
        model, parent_base, structural_records=records, case=7, test=0,
        normal=(0., 1., 0.))
    parent_provenance = v6_provenance(tgm=tgm, grid=grid, entry=parent_entry,
        case=7, test=0, plane_offset_m=parent_settings['plane_offset'],
        migration=Path(parent_report['migration_path']))
    if (parent_report.get('provenance') != parent_provenance or
            parent_report.get('complete') is not True or
            parent_report.get('stopped') != 'converged_block' or
            parent_report.get('steps', 0) % 100):
        raise ValueError('Genuine converged V6 Test0 required')
    parent_state, _, parent_history, parent_steps = load(
        parent_checkpoint, parent_prepared.state,
        expected_provenance=parent_provenance)
    metric = completion_metric(parent_state.forces,
        total_mass=native_total_mass(parent_state.masses),
        full_state_count=len(parent_state.positions), axisymmetric=False)
    if (not metric.complete or parent_steps != parent_report['steps'] or
            metric.combined_error != parent_report['combined_error_n'] or
            metric.threshold != parent_report['threshold_n'] or
            parent_history != history or parent_state.ramp !=
            prepared.state.ramp or parent_state.damping !=
            prepared.state.damping or
            len(parent_state.positions) != len(prepared.state.positions)):
        raise ValueError('Test0 completion or inherited Test1 controls differ')
    if (any(any(x != 0. for x in row) for row in
            (*prepared.state.forces, *prepared.state.velocities)) or
            prepared.state.step_counter != 0xffffffff):
        raise ValueError('Fresh Test1 dynamic reset differs')
    warm_state = replace(prepared.state, positions=parent_state.positions)
    own = 'tyres/tools/probe_sport_patch_warm_start_v1.py'
    provenance = {**cold, 'backend': 'warm_patch_probe_v1',
        'entry_derivation': 'isolated_test0_final_positions',
        'source_files': {**cold['source_files'], own: sha(ROOT / own)},
        'warm_start_parent_state_sha256': sha(parent_checkpoint / 'state.json.gz'),
        'warm_start_parent_control_sha256': sha(parent_checkpoint / 'control.json'),
        'warm_start_parent_report_sha256': sha(parent_report_path),
        'warm_start_parent_checkpoint_manifest_sha256':
            sha(parent_checkpoint / 'manifest.json'),
        'warm_start_position_count': len(parent_state.positions),
        'warm_start_position_rule': 'case7_test1_genuine_test0_final_only'}
    return (prepared, warm_state, settings, sweep, grid_kind, history,
            provenance, parent_report_path)


def solve(*, tgm: Path, grid: Path, entry: Path, resume: Path | None,
          step_limit: int, deadline_seconds: float, checkpoint: Path) -> dict:
    if not 1 <= step_limit <= 60000 or not 1 <= deadline_seconds <= 600:
        raise ValueError('Bounded 60k probe required')
    (prepared, warm_state, settings, sweep, grid_kind, history,
     provenance, parent_report_path) = _admit(tgm=tgm, grid=grid, entry=entry)
    if resume is None:
        state, contact, steps = (warm_state, prepared.plane_magnitudes, 0)
    else:
        state, contact, history, steps = load(
            resume, warm_state, expected_provenance=provenance)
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
    return {'case': 7, 'test': 1, 'steps': steps,
        'grid_kind': grid_kind, 'backend': 'warm_patch_probe_v1',
        'getters_per_block': 2, 'getter_calls_this_segment': getter_calls,
        'stopped': stopped, 'completion_checked': completion is not None,
        'complete': bool(completion and completion.complete),
        'combined_error_n': completion.combined_error if completion else None,
        'threshold_n': completion.threshold if completion else None,
        'plane_offset_m': settings['plane_offset'],
        'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
        'initial_patch_force_n': list(prepared.state.patch_force),
        'parent_report': str(parent_report_path.resolve()),
        'warm_start_rule': provenance['warm_start_position_rule'],
        'provenance': provenance, 'source_only': False}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tgm', 'grid', 'entry', 'checkpoint', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--resume', type=Path)
    p.add_argument('--step-limit', type=int, required=True)
    p.add_argument('--deadline-seconds', type=float, default=300.)
    a = p.parse_args()
    if a.out.exists() or a.checkpoint.exists():
        p.error('Fresh probe report/checkpoint paths required')
    result = solve(tgm=a.tgm, grid=a.grid, entry=a.entry, resume=a.resume,
        step_limit=a.step_limit, deadline_seconds=a.deadline_seconds,
        checkpoint=a.checkpoint)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
        ('case', 'test', 'steps', 'stopped', 'complete')}, indent=2))


if __name__ == '__main__':
    main()
