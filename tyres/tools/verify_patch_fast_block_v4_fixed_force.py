"""Fresh fixed-force Patch backend parity, not a native contact trajectory."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_fast_patch_block_v4 import FastPatchBlockV4
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.qsa_patch_contact_solver import advance_patch_contact
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.solve_patch_contact_bounded import _records
from tyres.tools.solve_patch_contact_fast_bounded import _raw_inputs
from tyres.tools.verify_patch_fast_v2 import compare, sha


def run(args):
    model = load_tgm(args.tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, grid_kind = _records(args.grid, counts=tuple(map(len, axes)),
                                   nodes=len(geometry_from_tgm(model)))
    base, history = _raw_inputs(args.controls, args.history)
    native = ROOT / 'tyres/output/reconstruction/native'
    results = []
    for case, test in ((7, 0), (9, 9)):
        prepared, settings, _ = prepare_fixed_force_patch_source_test(
            model, base, structural_records=records, case=case, test=test,
            normal=(0., 1., 0.))
        state = prepared.state
        contact = prepared.plane_magnitudes
        inputs = {**prepared.assembly_inputs,
            'stage_kernel': NativeQsaStages(native / 'rf2_qsa_stages.dll'),
            'bulk_batch_kernel': NativeBulkBatch(native / 'rf2_bulk_batch.dll')}
        for delta in (32, 33, 100):
            baseline_fast = FastQsaBackend(native / 'rf2_qsa_fast.dll',
                state=state, assembly_inputs=inputs)
            started = perf_counter()
            baseline = advance_patch_contact(state, contact, history,
                assembly_inputs=inputs, gas=prepared.gas,
                step_factor=settings['step_factor'],
                time_scale_s=settings['time_scale_s'],
                goal_load_n=settings['goal_load_n'], steps_done=0,
                step_limit=delta, deadline_seconds=300.,
                step_function=baseline_fast.step,
                force_getter=baseline_fast.observe, getters_per_block=2)
            baseline_s = perf_counter() - started
            candidate_fast = FastQsaBackend(native / 'rf2_qsa_fast.dll',
                state=state, assembly_inputs=inputs)
            block = FastPatchBlockV4(fast=candidate_fast,
                block_dll=native / 'rf2_qsa_fast_block_v4.dll')
            started = perf_counter()
            candidate = block.advance(state, contact, history,
                assembly_inputs=inputs, gas=prepared.gas,
                step_factor=settings['step_factor'],
                time_scale_s=settings['time_scale_s'],
                goal_load_n=settings['goal_load_n'], steps_done=0,
                step_limit=delta, getters_per_block=2)
            candidate_s = perf_counter() - started
            difference = compare(baseline, candidate)
            results.append({'case': case, 'test': test, 'delta': delta,
                'initial_patch_force_n': state.patch_force,
                'plane_offset_m': state.plane_offset,
                'baseline_width': baseline.state.width_parameter,
                'candidate_width': candidate.state.width_parameter,
                'baseline_steps': baseline.steps,
                'all_fields_bitwise_equal': difference is None,
                'first_difference': difference,
                'baseline_run_s': baseline_s, 'block_run_s': candidate_s,
                'run_speedup': baseline_s / candidate_s})
    return {'schema': 1, 'purpose': 'backend parity only; no native trajectory',
            'source_only': False,
            'controls_history_role': 'explicit carried scenario from Case0/Test5 entry; not Case7/9 native ancestry',
            'grid_kind': grid_kind,
            'inputs_sha256': {name: sha(path) for name, path in
                (('tgm', args.tgm), ('grid', args.grid),
                 ('controls', args.controls), ('history', args.history))},
            'v4_wrapper_sha256': sha(ROOT / 'tyres/reconstruction/qsa_fast_patch_block_v4.py'),
            'v4_dll_sha256': sha(native / 'rf2_qsa_fast_block_v4.dll'),
            'results': results,
            'all_exact': all(row['all_fields_bitwise_equal'] for row in results)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('tgm', 'grid', 'controls', 'history', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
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
