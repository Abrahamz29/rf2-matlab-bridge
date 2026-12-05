"""Explicitly migrate a verified Fast Patch checkpoint into V3 C blocks."""
from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_fast_patch_block_v3 import FastPatchBlockV3
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint import load, save
from tyres.tools.solve_patch_contact_bounded import _provenance, _records, sha
from tyres.tools.solve_patch_contact_fast_bounded import _fast_provenance, _raw_inputs


def block_provenance(fast_provenance: dict, parent_fast: Path) -> dict:
    manifest_path = parent_fast / 'manifest.json'
    if manifest_path.stat().st_size > 65536:
        raise ValueError('Fast parent manifest too large')
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('schema') != 1 or manifest.get('provenance') != fast_provenance:
        raise ValueError('Fast parent provenance mismatch')
    native = ROOT / 'tyres/output/reconstruction/native'
    sources = (
        'tyres/reconstruction/qsa_fast_patch_block_v3.py',
        'tyres/tools/solve_patch_contact_fast_block_v3_bounded.py',
        'tyres/tools/build_rf2_qsa_fast_block_v3.py',
        'tyres/tools/native/rf2_qsa_fast_block_v3.c',
    )
    return {**fast_provenance,
            'backend': 'fast_block_v3',
            'binary_sha256': {**fast_provenance['binary_sha256'],
                'rf2_qsa_fast_block_v3_checked.dll':
                    sha(native / 'rf2_qsa_fast_block_v3_checked.dll')},
            'source_files': {**fast_provenance['source_files'],
                **{name: sha(ROOT / name) for name in sources}},
            'block_build_sha256':
                sha(native / 'rf2_qsa_fast_block_v3_checked.build.json'),
            'migration_parent_fast': {
                'manifest_sha256': sha(manifest_path),
                'state_sha256': manifest['state_sha256'],
                'control_sha256': manifest['control_sha256'],
            }}


def solve(*, tgm: Path, grid: Path, controls: Path, history_file: Path,
          grid_origin: str, controls_origin: str, history_origin: str,
          case: int, test: int, parent_batch_checkpoint: Path,
          migration_parent_fast: Path, resume_block: Path | None,
          step_limit: int, deadline_seconds: float, checkpoint: Path,
          getters_per_block: int = 2) -> dict:
    origins = (grid_origin, controls_origin, history_origin)
    if (case not in range(7) or test not in range(10) or
            any(value not in ('source', 'native', 'source_native_seeded')
                for value in origins) or getters_per_block not in (0, 2) or
            not 0 < deadline_seconds <= 600):
        raise ValueError('Explicit valid Case0..6 inputs and bounds required')
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, grid_kind = _records(grid, counts=tuple(map(len, axes)),
                                   nodes=len(geometry_from_tgm(model)))
    base, _ = _raw_inputs(controls, history_file)
    prepared, settings, sweep = prepare_patch_source_test(model, base,
        structural_records=records, case=case, test=test,
        normal=(0., 1., 0.))
    batch = _provenance(tgm, grid, controls, history_file,
        grid_origin=grid_origin, controls_origin=controls_origin,
        history_origin=history_origin, case=case, test=test,
        plane_offset_m=settings['plane_offset'], backend='batch',
        getters_per_block=getters_per_block)
    parent_batch_checkpoint = Path(parent_batch_checkpoint)
    _, _, _, batch_steps = load(parent_batch_checkpoint, prepared.state,
                               expected_provenance=batch)
    fast_provenance = _fast_provenance(batch, parent_batch_checkpoint)
    migration_parent_fast = Path(migration_parent_fast)
    parent_state, parent_contact, parent_history, parent_steps = load(
        migration_parent_fast, prepared.state,
        expected_provenance=fast_provenance)
    if parent_steps < batch_steps:
        raise ValueError('Fast parent predates its Batch parent')
    provenance = block_provenance(fast_provenance, migration_parent_fast)
    if resume_block is None:
        state, contact, history, steps = (parent_state, parent_contact,
                                          parent_history, parent_steps)
    else:
        state, contact, history, steps = load(resume_block, prepared.state,
                                              expected_provenance=provenance)
        if steps < parent_steps:
            raise ValueError('Block checkpoint predates migration parent')
    if step_limit <= steps or step_limit > 30000:
        raise ValueError('Step limit must advance within 30000')
    native = ROOT / 'tyres/output/reconstruction/native'
    inputs = {**prepared.assembly_inputs,
        'stage_kernel': NativeQsaStages(native / 'rf2_qsa_stages.dll'),
        'bulk_batch_kernel': NativeBulkBatch(native / 'rf2_bulk_batch.dll')}
    fast = FastQsaBackend(native / 'rf2_qsa_fast.dll',
                          state=state, assembly_inputs=inputs)
    block = FastPatchBlockV3(fast=fast,
        block_dll=native / 'rf2_qsa_fast_block_v3_checked.dll')
    started = monotonic()
    getter_calls = 0
    last_completion = None
    stopped = 'step_limit'
    while steps < step_limit:
        if steps > parent_steps and monotonic() - started >= deadline_seconds:
            stopped = 'wall_time_limit'
            break
        progress = block.advance(state, contact, history,
            assembly_inputs=inputs, gas=prepared.gas,
            step_factor=settings['step_factor'],
            time_scale_s=settings['time_scale_s'],
            goal_load_n=settings['goal_load_n'], steps_done=steps,
            step_limit=min(steps + 100, step_limit),
            getters_per_block=getters_per_block)
        state, contact, history, steps = (progress.state, progress.contact,
                                          progress.history, progress.steps)
        getter_calls += progress.getter_calls
        if progress.completion is not None:
            last_completion = progress.completion
        if progress.stopped == 'converged_block':
            stopped = progress.stopped
            break
    if steps <= (parent_steps if resume_block is None else
                 load(resume_block, prepared.state,
                      expected_provenance=provenance)[3]):
        raise ValueError('No step completed within deadline')
    final = replace(progress, completion=last_completion,
                    stopped=stopped, getter_calls=getter_calls)
    save(checkpoint, final, provenance=provenance)
    return {'case': case, 'test': test, 'steps': steps,
            'grid_kind': grid_kind, 'backend': 'fast_block_v3',
            'getters_per_block': getters_per_block,
            'getter_calls_this_segment': getter_calls,
            'stopped': stopped,
            'completion_checked': last_completion is not None,
            'complete': bool(last_completion and last_completion.complete),
            'combined_error_n': (last_completion.combined_error
                                 if last_completion else None),
            'threshold_n': (last_completion.threshold
                            if last_completion else None),
            'plane_offset_m': settings['plane_offset'],
            'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
            'provenance': provenance, 'batch_parent_steps': batch_steps,
            'migration_parent_fast_steps': parent_steps,
            'source_only': all(origin == 'source' for origin in origins)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tgm', 'grid', 'controls', 'history'):
        p.add_argument('--' + name, type=Path, required=True)
    origins = ('source', 'native', 'source_native_seeded')
    for name in ('grid', 'controls', 'history'):
        p.add_argument('--' + name + '-origin', choices=origins, required=True)
    p.add_argument('--case', type=int, required=True)
    p.add_argument('--test', type=int, required=True)
    p.add_argument('--parent-batch-checkpoint', type=Path, required=True)
    p.add_argument('--migration-parent-fast', type=Path, required=True)
    p.add_argument('--resume-block', type=Path)
    p.add_argument('--step-limit', type=int, required=True)
    p.add_argument('--deadline-seconds', type=float, default=120.)
    p.add_argument('--getters-per-block', type=int, choices=(0, 2), default=2)
    p.add_argument('--checkpoint', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    if a.out.exists() or a.checkpoint.exists():
        p.error('Fresh output and checkpoint paths required')
    result = solve(tgm=a.tgm, grid=a.grid, controls=a.controls,
        history_file=a.history, grid_origin=a.grid_origin,
        controls_origin=a.controls_origin, history_origin=a.history_origin,
        case=a.case, test=a.test,
        parent_batch_checkpoint=a.parent_batch_checkpoint,
        migration_parent_fast=a.migration_parent_fast,
        resume_block=a.resume_block, step_limit=a.step_limit,
        deadline_seconds=a.deadline_seconds, checkpoint=a.checkpoint,
        getters_per_block=a.getters_per_block)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
        ('case', 'test', 'steps', 'stopped', 'complete', 'source_only')}, indent=2))


if __name__ == '__main__':
    main()
