"""Compare full structural C blocks against actual per-step continuation."""
import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.tools.tyre_build_backend import NATIVE, source_controls, build_provenance, construction_sha
from tyres.tools.tyre_build_checkpoint import admit, restore
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_fast_patch_block_v7 import FastPatchBlockV7
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch


def digest(rows):
    result = hashlib.sha256()
    for row in rows:
        result.update(struct.pack('<' + 'd' * len(row), *row))
    return result.hexdigest()


def verify(checkpoint, tgm, *, steps=100):
    model = load_tgm(tgm).require_valid()
    base, mass = source_controls(model)
    previous = json.loads((Path(checkpoint) / 'manifest.json').read_text())['provenance']
    provenance = build_provenance(previous.get('axisymmetricEngine', 'python'), None,
        previous.get('fullStructuralEngine', 'step'))
    controls, parent_sha, _ = admit(checkpoint, model=model,
        construction_sha=construction_sha(model), fresh_base=base, provenance=provenance)
    if controls['currentTestIndex'] not in (3, 4) or not controls['initialized']:
        raise ValueError('Actual initialized full structural test required')
    pipeline = StructuralPipeline(model, controls['base'], total_mass=mass,
        condition=dict(gauge_pressure=model.axes['GaugePressure'][0],
            temperature=model.axes['CarcassTemperature'][0], rotation_squared=model.axes['RotationSquared'][0]),
        adaptive_history=AdaptiveHistory(0, 0., 0., 0., 0), display_counter=0, rounding_policy='nearest_even')
    _, initial, _ = restore(pipeline, controls, checkpoint, model=model)
    settings = pipeline.current_settings
    results = []
    elapsed = []
    for block_mode in (False, True):
        state, contact, history = pipeline.state, pipeline.contact, pipeline.history
        inputs = {**pipeline.prepared.assembly_inputs, 'bulk_batch_kernel':NativeBulkBatch(NATIVE/'rf2_bulk_batch.dll')}
        fast = FastQsaBackend(NATIVE/'rf2_qsa_fast.dll', state=state, assembly_inputs=inputs)
        block = FastPatchBlockV7(fast=fast, block_dll=NATIVE/'rf2_qsa_fast_block_v4.dll') if block_mode else None
        done = initial
        started = monotonic()
        while done < initial + steps:
            if block_mode:
                target = min(initial + steps, done + 100 - done % 100)
                result = block.advance(state, contact, history, assembly_inputs=inputs,
                    gas=pipeline.prepared.gas, step_factor=settings['step_factor'],
                    time_scale_s=settings['time_scale_s'], goal_load_n=settings['goal_load_n'],
                    steps_done=done, step_limit=target, getters_per_block=0)
                state, contact, history, done = result.state, result.contact, result.history, result.steps
            else:
                result = fast.step(state, assembly_inputs=inputs, gas=pipeline.prepared.gas,
                    step_factor=settings['step_factor'], time_scale=settings['time_scale_s'],
                    goal_load=settings['goal_load_n'], auto_damping=True)
                state, contact = result.state, result.assembly.plane_magnitudes
                metric = completion_metric(state.forces, total_mass=mass, full_state_count=len(state.positions), axisymmetric=False)
                observation = adaptive_update(history, mean_force=metric.mean_force_norm,
                    ramp=state.ramp, user_dt_multiplier=settings['step_factor'], round_to_int=round)
                history = observation.history
                state = replace(state, ramp=observation.ramp)
                done += 1
            if done % 100 == 0:
                metric = completion_metric(state.forces, total_mass=mass, full_state_count=len(state.positions), axisymmetric=False)
                if metric.complete:
                    break
        elapsed.append(monotonic()-started)
        results.append((state, contact, history, done))
    a, b = results
    comparisons = {name:digest(getattr(a[0],name))==digest(getattr(b[0],name)) for name in ('positions','velocities','forces')}
    rotations = lambda state: (r.rotation for group in state.bulk_groups for cell in group for r in cell.tetra_records)
    comparisons.update(rotations=digest(rotations(a[0]))==digest(rotations(b[0])),
        contact=digest((a[1],))==digest((b[1],)), history=a[2]==b[2], steps=a[3]==b[3],
        ramp=a[0].ramp==b[0].ramp, damping=a[0].damping==b[0].damping)
    if not all(comparisons.values()):
        raise AssertionError(comparisons)
    return dict(parentManifestSha256=parent_sha, testIndex=controls['currentTestIndex'],
        initialCaseSteps=initial, finalCaseSteps=a[3], comparisons=comparisons,
        perStepSeconds=elapsed[0], blockSeconds=elapsed[1], gettersPerBlock=0,
        nativeEndToEndParityClaim=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--tgm', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    result = verify(args.checkpoint, args.tgm)
    args.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))
