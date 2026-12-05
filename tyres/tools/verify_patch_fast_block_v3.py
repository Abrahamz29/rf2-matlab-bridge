"""Verify resident C block against the unchanged Python Fast trajectory."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_fast_patch_block_v3 import FastPatchBlockV3
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_contact_solver import advance_patch_contact
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint import load
from tyres.tools.solve_patch_contact_bounded import _records
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs
from tyres.tools.verify_patch_fast_v2 import compare, sha


def run(args):
    report = json.loads(args.report.read_text())
    provenance = report['provenance']
    for relative, expected in provenance['source_files'].items():
        if sha(ROOT / relative) != expected:
            raise ValueError(f'Checkpoint source changed: {relative}')
    native = ROOT / 'tyres/output/reconstruction/native'
    for name, expected in provenance['binary_sha256'].items():
        if sha(native / name) != expected:
            raise ValueError(f'Checkpoint binary changed: {name}')
    for name, path in [('tgm', args.tgm), ('grid', args.grid),
                       ('controls', args.controls), ('history', args.history)]:
        if sha(path) != provenance[name + '_sha256']:
            raise ValueError(f'Checkpoint {name} changed')
    model = load_tgm(args.tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(args.grid, counts=tuple(map(len, axes)),
                          nodes=len(geometry_from_tgm(model)))
    base, _ = _raw_inputs(args.controls, args.history)
    prepared, settings, _ = prepare_patch_source_test(model, base,
        structural_records=records, case=report['case'], test=report['test'],
        normal=(0., 1., 0.))
    state, contact, history, steps = load(args.checkpoint, prepared.state,
                                           expected_provenance=provenance)
    if steps != report['steps']:
        raise ValueError('Report/checkpoint step mismatch')
    inputs = {**prepared.assembly_inputs,
        'stage_kernel': NativeQsaStages(native / 'rf2_qsa_stages.dll'),
        'bulk_batch_kernel': NativeBulkBatch(native / 'rf2_bulk_batch.dll')}
    original_steps = steps
    if args.preadvance:
        warm_fast = FastQsaBackend(native / 'rf2_qsa_fast.dll',
                                   state=state, assembly_inputs=inputs)
        warm = advance_patch_contact(state, contact, history,
            assembly_inputs=inputs, gas=prepared.gas,
            step_factor=settings['step_factor'],
            time_scale_s=settings['time_scale_s'],
            goal_load_n=settings['goal_load_n'], steps_done=steps,
            step_limit=steps + args.preadvance, deadline_seconds=300.,
            step_function=warm_fast.step, force_getter=warm_fast.observe,
            getters_per_block=report['getters_per_block'])
        if warm.steps != steps + args.preadvance:
            raise ValueError('Pre-advance ended early')
        state, contact, history, steps = (warm.state, warm.contact,
                                          warm.history, warm.steps)
    rows = []
    for delta in args.deltas:
        old_fast = FastQsaBackend(native / 'rf2_qsa_fast.dll',
                                  state=state, assembly_inputs=inputs)
        started = perf_counter()
        baseline = advance_patch_contact(state, contact, history,
            assembly_inputs=inputs, gas=prepared.gas,
            step_factor=settings['step_factor'],
            time_scale_s=settings['time_scale_s'],
            goal_load_n=settings['goal_load_n'], steps_done=steps,
            step_limit=steps + delta, deadline_seconds=300.,
            step_function=old_fast.step, force_getter=old_fast.observe,
            getters_per_block=report['getters_per_block'])
        baseline_s = perf_counter() - started
        new_fast = FastQsaBackend(native / 'rf2_qsa_fast.dll',
                                  state=state, assembly_inputs=inputs)
        block = FastPatchBlockV3(fast=new_fast,
                                 block_dll=native / 'rf2_qsa_fast_block_v3_checked.dll')
        started = perf_counter()
        candidate = None
        current_state, current_contact, current_history, current_steps = (
            state, contact, history, steps)
        getter_count = 0
        while current_steps < steps + delta:
            candidate = block.advance(current_state, current_contact,
                current_history, assembly_inputs=inputs, gas=prepared.gas,
                step_factor=settings['step_factor'],
                time_scale_s=settings['time_scale_s'],
                goal_load_n=settings['goal_load_n'], steps_done=current_steps,
                step_limit=min(current_steps + 100, steps + delta),
                getters_per_block=report['getters_per_block'])
            current_state, current_contact, current_history, current_steps = (
                candidate.state, candidate.contact, candidate.history,
                candidate.steps)
            getter_count += candidate.getter_calls
            if candidate.stopped == 'converged_block':
                break
        candidate = __import__('dataclasses').replace(candidate,
            getter_calls=getter_count)
        candidate_s = perf_counter() - started
        difference = compare(baseline, candidate)
        rows.append({'delta': delta, 'start_steps': steps,
            'end_steps': baseline.steps, 'getter_calls': baseline.getter_calls,
            'all_fields_bitwise_equal': difference is None,
            'first_difference': difference,
            'baseline_run_s': baseline_s, 'block_run_s': candidate_s,
            'run_speedup': baseline_s / candidate_s})
    return {'schema': 1, 'checkpoint': str(args.checkpoint),
            'checkpoint_steps': original_steps, 'preadvance': args.preadvance,
            'checkpoint_manifest_sha256': sha(args.checkpoint / 'manifest.json'),
            'block_source_sha256': sha(ROOT / 'tyres/tools/native/rf2_qsa_fast_block_v3.c'),
            'block_wrapper_sha256': sha(ROOT / 'tyres/reconstruction/qsa_fast_patch_block_v3.py'),
            'block_dll_sha256': sha(native / 'rf2_qsa_fast_block_v3_checked.dll'),
            'results': rows,
            'all_exact': all(row['all_fields_bitwise_equal'] for row in rows)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('report', 'checkpoint', 'tgm', 'grid', 'controls', 'history', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--deltas', type=int, nargs='+', default=[32, 33, 100])
    p.add_argument('--preadvance', type=int, default=0)
    args = p.parse_args()
    if args.out.exists():
        p.error('Fresh output path required')
    result = run(args)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(result['results'], indent=2))
    if not result['all_exact']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
