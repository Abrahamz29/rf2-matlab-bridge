"""Gated fresh structural result -> bounded first Patch contact test.

No native-seeded warm certificate is accepted. A complete, integrity-checked
five-test fresh structural predecessor is required by the production entry.
"""
import argparse
from dataclasses import asdict, replace
import json
import math
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.tools.tyre_build_backend import (NATIVE, admit_source_model, sha,
    construction_sha, source_controls, build_provenance)
from tyres.tools.tyre_build_checkpoint import admit, restore
from tyres.tools.tyre_build_provenance import matches_structure_provenance, singleton_patch_checkpoint_provenance
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_warm_start_v1 import select_patch_start_positions
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_fast_patch_block_v7 import FastPatchBlockV7
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.qsa_patch_contact_solver import PatchContactProgress
from tyres.tools.patch_contact_checkpoint_v6 import load, save


def prepare_declared(model, profile, base, history):
    """Low-level arithmetic helper, also usable with explicitly declared test controls.

    This function alone certifies no predecessor; production admission is in
    completed_predecessor. Never label a declared-control unit fixture a solve.
    """
    if not isinstance(history, AdaptiveHistory):
        raise ValueError('Explicit adaptive history required')
    prepared, settings, sweep = prepare_patch_source_test(model, base,
        structural_records=[profile], case=0, test=0, normal=(0., 1., 0.))
    selected = select_patch_start_positions(case=0, test=0, structural_test_count=5,
        fresh_positions=prepared.state.positions, cache=None)
    state = replace(prepared.state, positions=selected.positions)
    return prepared, settings, sweep, state, selected.proof


def completed_predecessor(result_path, tgm):
    result_path = Path(result_path).resolve()
    result = json.loads(result_path.read_text())
    if (result.get('kind') != 'qsa_structure' or
            result.get('status') != 'structure_complete' or
            result.get('currentTestIndex') != 5 or
            result.get('nativeSolvedInputUsed') is not False or
            result.get('runtimeReady') is not False or
            len(result.get('completedTests', [])) != 5):
        raise ValueError('All five genuinely source-converged structural tests are required before Patch start')
    model = admit_source_model(load_tgm(tgm), patch_sweep=True)
    if any(len(axis) != 1 for axis in model.axes.values()):
        raise ValueError('A singleton Patch predecessor requires one value on each QSA axis')
    fingerprint = construction_sha(model)
    base, mass = source_controls(model)
    expected = build_provenance(result.get('axisymmetricEngine', 'python'),
        result.get('axisymmetricLibrary'), result.get('fullStructuralEngine', 'step'))
    provenance = result.get('provenance')
    if result.get('sourceSha256') != model.sha256 or not matches_structure_provenance(provenance, expected):
        raise ValueError('Structural report does not match the TGM and solver')
    checkpoint = Path(result['checkpointDirectory'])
    controls, manifest_sha, _ = admit(checkpoint, model=model,
        construction_sha=fingerprint, fresh_base=base, provenance=provenance)
    if (controls['currentTestIndex'] != 5 or controls['initialized'] or
            result['completedTests'] != controls['completedTests']):
        raise ValueError('Structural report and verified terminal checkpoint differ')
    pipeline = StructuralPipeline(model, controls['base'], total_mass=mass,
        condition=dict(gauge_pressure=model.axes['GaugePressure'][0],
            temperature=model.axes['CarcassTemperature'][0], rotation_squared=model.axes['RotationSquared'][0]),
        adaptive_history=AdaptiveHistory(0, 0., 0., 0., 0), display_counter=0,
        rounding_policy='nearest_even')
    restore(pipeline, controls, checkpoint, model=model)
    # Profile-only setup intentionally has no invented H9..11 volume words.
    profile = controls['completedTests'][0]['lookup_profile_f64']
    base = {**controls['base'], 'ramp': pipeline.state.ramp, 'damping': pipeline.state.damping}
    lineage = dict(structuralResultSha256=sha(result_path),
        structuralManifestSha256=manifest_sha, structuralSteps=controls['structuralSteps'],
        inheritedDisplayCounter=controls['displayCounter'], structuralCompletedTests=5)
    return model, profile, base, pipeline.history, lineage, provenance


def advance_prepared(prepared, settings, state, contact, history, *,
                     initial_steps=0, max_steps=100, max_seconds=120.):
    if (type(max_steps) is not int or not 1 <= max_steps <= 60000 or
            not 0 <= initial_steps < 60000 or
            type(max_seconds) not in (int, float) or not math.isfinite(max_seconds) or
            not 1 <= max_seconds <= 7200):
        raise ValueError('Bounded Patch step/time limits required')
    inputs = {**prepared.assembly_inputs,
        'bulk_batch_kernel': NativeBulkBatch(NATIVE / 'rf2_bulk_batch.dll')}
    fast = FastQsaBackend(NATIVE / 'rf2_qsa_fast.dll', state=state, assembly_inputs=inputs)
    block = FastPatchBlockV7(fast=fast, block_dll=NATIVE / 'rf2_qsa_fast_block_v4.dll')
    started = monotonic()
    steps = initial_steps
    limit = min(60000, steps + max_steps)
    completion = None
    getter_calls = 0
    stopped = 'step_limit'
    while steps < limit:
        if steps > initial_steps and monotonic() - started >= max_seconds:
            stopped = 'wall_time_limit'
            break
        progress = block.advance(state, contact, history, assembly_inputs=inputs,
            gas=prepared.gas, step_factor=settings['step_factor'],
            time_scale_s=settings['time_scale_s'], goal_load_n=settings['goal_load_n'],
            steps_done=steps, step_limit=min(steps + 100, limit), getters_per_block=2)
        state, contact, history, steps = progress.state, progress.contact, progress.history, progress.steps
        getter_calls += progress.getter_calls
        if progress.completion is not None:
            completion = progress.completion
        if progress.stopped == 'converged_block':
            stopped = progress.stopped
            break
    return PatchContactProgress(state, tuple(contact), history, steps, completion, stopped, getter_calls)


def run_start(*, structural_result, tgm, out, max_steps=100, max_seconds=120., resume=None):
    started = monotonic()
    model, profile, base, history, lineage, physics = completed_predecessor(structural_result, tgm)
    prepared, settings, sweep, state, warm_proof = prepare_declared(model, profile, base, history)
    profile_bytes = struct.pack(f'<{len(profile)}d', *profile)
    import hashlib
    sources = ('tyre_build_patch_start.py', 'patch_contact_checkpoint_v6.py')
    reconstruction = ('qsa_patch_source_setup.py', 'qsa_patch_structural_grid.py',
        'qsa_patch_plane_prepare.py', 'qsa_patch_warm_start_v1.py', 'qsa_fast_patch_block_v7.py')
    provenance = dict(tgm_sha256=model.sha256, origin='fresh_tgm_source',
        structural_lineage=lineage, structural_physics=physics,
        profile_sha256=hashlib.sha256(profile_bytes).hexdigest(),
        source_files={**{name: sha(ROOT / 'tyres/tools' / name) for name in sources},
            **{name: sha(ROOT / 'tyres/reconstruction' / name) for name in reconstruction}},
        block_binary_sha256=sha(NATIVE / 'rf2_qsa_fast_block_v4.dll'),
        block_manifest_sha256=sha(NATIVE / 'rf2_qsa_fast_block_v4.build.json'),
        case=0, test=0, getters_per_block=2)
    contact, steps = prepared.plane_magnitudes, 0
    if resume is not None:
        expected = singleton_patch_checkpoint_provenance(resume, provenance)
        state, contact, history, steps = load(Path(resume), prepared.state, expected_provenance=expected)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out / 'profile.f64le').write_bytes(profile_bytes)
    (out / 'initial-controls.json').write_text(json.dumps(settings, indent=2) + '\n')
    (out / 'initial-history.json').write_text(json.dumps(asdict(history), indent=2) + '\n')
    (out / 'sweep.json').write_text(json.dumps(sweep, indent=2) + '\n')
    progress = advance_prepared(prepared, settings, state, contact, history,
        initial_steps=steps, max_steps=max_steps, max_seconds=max_seconds)
    checkpoint = out / 'state.checkpoint'
    save(checkpoint, progress, provenance=provenance)
    report = dict(kind='fresh_structure_first_patch', runtimeReady=False,
        case=0, test=0, patchSteps=progress.steps, invocationSteps=progress.steps-steps,
        complete=progress.stopped == 'converged_block', stopped=progress.stopped,
        completion=None if progress.completion is None else asdict(progress.completion),
        sourceOnly=True, nativeSolvedInputUsed=False, provenance=provenance,
        stateCheckpoint=str(checkpoint.resolve()), positionSelection=warm_proof,
        inheritedAdaptiveCounter=history.counter, adaptiveHistory=asdict(progress.history),
        nominalDeflectionStepM=sweep['nominal_deflection_step_m'],
        planeOffsetM=settings['plane_offset'], getterCalls=progress.getter_calls,
        elapsedSeconds=monotonic()-started,
        validationScope='Fresh source ancestry; complete structural-to-Patch native comparison pending',
        limitations=['Only Patch Case0/Test0; no successors, PatchD or full lookup export',
            'A bounded contact state is not a converged Patch record'])
    (out / 'result.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--structural-result', type=Path, required=True)
    parser.add_argument('--tgm', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--resume', type=Path)
    parser.add_argument('--max-steps', type=int, default=100)
    parser.add_argument('--max-seconds', type=float, default=120.)
    args = parser.parse_args()
    result = run_start(structural_result=args.structural_result, tgm=args.tgm,
        out=args.out, resume=args.resume, max_steps=args.max_steps, max_seconds=args.max_seconds)
    print(json.dumps({key: result[key] for key in ('patchSteps', 'complete', 'runtimeReady')}))


if __name__ == '__main__':
    main()
