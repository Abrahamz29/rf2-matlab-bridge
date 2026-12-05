"""Bounded fixed-force Patch Cases7..10 from a verified V4 handoff entry."""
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
from tyres.reconstruction.qsa_fast_patch_block_v4 import FastPatchBlockV4
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint import load, save
from tyres.tools.solve_patch_contact_bounded import _provenance, _records, sha
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs


def v4_provenance(*, tgm: Path, grid: Path, entry: Path, case: int,
                  test: int, plane_offset_m: float) -> dict:
    entry = Path(entry)
    manifest_path = entry / 'manifest.json'
    if manifest_path.stat().st_size > 65536:
        raise ValueError('V4 entry manifest too large')
    manifest = json.loads(manifest_path.read_text())
    controls, history = entry / 'controls.json', entry / 'history.json'
    if (manifest.get('schema') != 1 or
            (manifest.get('next_case'), manifest.get('next_test')) !=
            (case, test) or manifest.get('next_plane_offset_m') !=
            plane_offset_m or
            manifest.get('tgm_sha256') != sha(tgm) or
            manifest.get('grid_sha256') != sha(grid) or
            manifest.get('controls_sha256') != sha(controls) or
            manifest.get('history_sha256') != sha(history) or
            manifest.get('handoff_producer_sha256') != sha(
                ROOT / 'tyres/tools/prepare_sport_patch_next_block_v4.py')):
        raise ValueError('V4 entry inputs/producer differ')
    previous_report = Path(manifest['previous_report'])
    previous_checkpoint = Path(manifest['previous_checkpoint'])
    if (sha(previous_report) != manifest['previous_report_sha256'] or
            sha(previous_checkpoint / 'manifest.json') !=
            manifest['previous_checkpoint_manifest_sha256']):
        raise ValueError('V4 predecessor file changed')
    origins = manifest['input_origin']
    if set(origins) != {'grid_origin', 'controls_origin', 'history_origin'} or \
            any(value not in ('source', 'native', 'source_native_seeded')
                for value in origins.values()):
        raise ValueError('Explicit V4 input ancestry required')
    base = _provenance(tgm, grid, controls, history,
        grid_origin=origins['grid_origin'],
        controls_origin=origins['controls_origin'],
        history_origin=origins['history_origin'], case=case, test=test,
        plane_offset_m=plane_offset_m, backend='python',
        getters_per_block=2)
    sources = (
        'tyres/reconstruction/qsa_patch_source_setup_v2.py',
        'tyres/reconstruction/qsa_patch_force_defaults_v2.py',
        'tyres/reconstruction/qsa_fast_backend.py',
        'tyres/reconstruction/qsa_fast_patch_block_v4.py',
        'tyres/tools/solve_patch_contact_fast_block_v4_bounded.py',
        'tyres/tools/prepare_sport_patch_next_block_v4.py',
        'tyres/tools/build_rf2_qsa_fast_block_v4.py',
        'tyres/tools/native/rf2_qsa_fast_block_v4.c',
        'tyres/tools/native/rf2_qsa_fast_block_v3.c',
        'tyres/tools/native/rf2_qsa_fast.c',
        'tyres/tools/native/rf2_bulk_batch.c',
        'tyres/tools/native/rf2_bulk.c',
        'tyres/tools/native/rf2_qsa_stages.c',
    )
    native = ROOT / 'tyres/output/reconstruction/native'
    binaries = ('rf2_qsa_fast.dll', 'rf2_qsa_fast_block_v4.dll',
                'rf2_bulk_batch.dll', 'rf2_qsa_stages.dll')
    return {**base, 'backend': 'fast_block_v4',
            'source_files': {**base['source_files'],
                **{name: sha(ROOT / name) for name in sources}},
            'binary_sha256': {name: sha(native / name) for name in binaries},
            'fast_build_sha256': sha(native / 'rf2_qsa_fast.build.json'),
            'block_build_sha256':
                sha(native / 'rf2_qsa_fast_block_v4.build.json'),
            'entry_manifest_sha256': sha(manifest_path),
            'previous_report_sha256': manifest['previous_report_sha256'],
            'previous_checkpoint_manifest_sha256':
                manifest['previous_checkpoint_manifest_sha256']}


def solve(*, tgm: Path, grid: Path, entry: Path, case: int, test: int,
          resume: Path | None, step_limit: int, deadline_seconds: float,
          checkpoint: Path) -> dict:
    if (case not in range(7, 11) or test not in range(10) or
            not 0 < deadline_seconds <= 600 or
            not 1 <= step_limit <= 30000):
        raise ValueError('Bounded V4 Case7..10 inputs required')
    entry = Path(entry)
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, grid_kind = _records(grid, counts=tuple(map(len, axes)),
                                   nodes=len(geometry_from_tgm(model)))
    base, initial_history = _raw_inputs(entry / 'controls.json',
                                         entry / 'history.json')
    prepared, settings, sweep = prepare_fixed_force_patch_source_test(
        model, base, structural_records=records, case=case, test=test,
        normal=(0., 1., 0.))
    provenance = v4_provenance(tgm=tgm, grid=grid, entry=entry,
        case=case, test=test, plane_offset_m=settings['plane_offset'])
    if resume is None:
        state, contact, history, steps = (prepared.state,
            prepared.plane_magnitudes, initial_history, 0)
    else:
        state, contact, history, steps = load(resume, prepared.state,
                                              expected_provenance=provenance)
    if step_limit <= steps:
        raise ValueError('Step limit must advance V4 state')
    native = ROOT / 'tyres/output/reconstruction/native'
    inputs = {**prepared.assembly_inputs,
        'stage_kernel': NativeQsaStages(native / 'rf2_qsa_stages.dll'),
        'bulk_batch_kernel': NativeBulkBatch(native / 'rf2_bulk_batch.dll')}
    fast = FastQsaBackend(native / 'rf2_qsa_fast.dll',
                          state=state, assembly_inputs=inputs)
    block = FastPatchBlockV4(fast=fast,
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
        raise ValueError('V4 deadline before first block')
    final = replace(progress, completion=completion,
                    stopped=stopped, getter_calls=getter_calls)
    save(checkpoint, final, provenance=provenance)
    return {'case': case, 'test': test, 'steps': steps,
            'grid_kind': grid_kind, 'backend': 'fast_block_v4',
            'getters_per_block': 2,
            'getter_calls_this_segment': getter_calls,
            'stopped': stopped, 'completion_checked': completion is not None,
            'complete': bool(completion and completion.complete),
            'combined_error_n': (completion.combined_error
                                 if completion else None),
            'threshold_n': (completion.threshold if completion else None),
            'plane_offset_m': settings['plane_offset'],
            'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
            'initial_patch_force_n': list(prepared.state.patch_force),
            'provenance': provenance,
            'source_only': all(provenance[key] == 'source' for key in
                ('grid_origin', 'controls_origin', 'history_origin'))}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tgm', 'grid', 'entry', 'checkpoint', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--case', type=int, required=True)
    p.add_argument('--test', type=int, required=True)
    p.add_argument('--resume', type=Path)
    p.add_argument('--step-limit', type=int, required=True)
    p.add_argument('--deadline-seconds', type=float, default=300.)
    a = p.parse_args()
    if a.out.exists() or a.checkpoint.exists():
        p.error('Fresh output/checkpoint paths required')
    result = solve(tgm=a.tgm, grid=a.grid, entry=a.entry,
        case=a.case, test=a.test, resume=a.resume,
        step_limit=a.step_limit, deadline_seconds=a.deadline_seconds,
        checkpoint=a.checkpoint)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: result[key] for key in
        ('case', 'test', 'steps', 'stopped', 'complete', 'source_only')}, indent=2))


if __name__ == '__main__':
    main()
