"""Independent exact baseline/batch replay across Case3 rotation and UI gates."""
from __future__ import annotations

from dataclasses import replace
import argparse
import json
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from solve_sport_case3_bounded import _start, _inputs, ENTRY, FIRSTSTEP, COUNT  # noqa: E402
from sport_case3_checkpoint import load  # noqa: E402
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch  # noqa: E402
from tyres.reconstruction.qsa_step import nonaxisymmetric_step as baseline_step  # noqa: E402
from tyres.reconstruction.qsa_step_batched import nonaxisymmetric_step as batch_step  # noqa: E402
from tyres.reconstruction.qsa_force_assembly_batched import assemble_forces as batch_assembly  # noqa: E402
from tyres.reconstruction.qsa_air_volume import air_volume  # noqa: E402
from tyres.reconstruction.qsa_automated import adaptive_update  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.qsa_relaxation_driver import refresh_observation  # noqa: E402


def _equal(left, right) -> bool:
    return all(struct.pack('<d', a) == struct.pack('<d', b)
               for a, b in zip(left, right, strict=True))


def _vectors(left, right) -> bool:
    return all(_equal(a, b) for a, b in zip(left, right, strict=True))


def _rotations(groups):
    return tuple(tuple(t.rotation for t in cell.tetra_records)
                 for group in groups for cell in group)


def _state_equal(a, b, contact_a, contact_b, history_a, history_b):
    rotations_a, rotations_b = _rotations(a.bulk_groups), _rotations(b.bulk_groups)
    return {'forces': _vectors(a.forces, b.forces),
            'positions': _vectors(a.positions, b.positions),
            'velocities': _vectors(a.velocities, b.velocities),
            'contact': _equal(contact_a, contact_b),
            'rotations': all(_equal(x, y) for cell_a, cell_b in
                             zip(rotations_a, rotations_b, strict=True)
                             for x, y in zip(cell_a, cell_b, strict=True)),
            'controls': (a.ramp == b.ramp and a.damping == b.damping and
                         a.plane_offset == b.plane_offset and
                         a.patch_force == b.patch_force and
                         a.width_parameter == b.width_parameter and
                         a.step_counter == b.step_counter),
            'history': history_a == history_b,
            'rotation_records': len(rotations_a) * 10}


def _refresh_batch(state, inputs, gas):
    pressure = gas.pressure_pa
    if not gas.fixed_pressure:
        volume = air_volume(state.positions,
                            [g[0] for g in inputs['inner_geometry']],
                            section_count=inputs['sections'],
                            layer_count=inputs['layers'],
                            rim_volume=gas.rim_volume).volume
        pressure = gas.moles * 8.31447215 * gas.temperature_k / volume
    result = batch_assembly(
        state.positions, state.velocities, state.masses,
        bulk_groups=state.bulk_groups, plane_offset=state.plane_offset,
        patch_force=state.patch_force, width_parameter=state.width_parameter,
        inner_pressure=pressure, refresh_rotations=False,
        capture_stages=False, **inputs)
    state = replace(state, forces=result.forces, bulk_groups=result.bulk_groups,
                    patch_force=result.feedback.patch_force,
                    width_parameter=result.feedback.width_parameter)
    return state, pressure, result.plane_magnitudes


def run(max_step: int, resume: Path | None = None) -> dict:
    if resume is None and max_step not in (33, 100):
        raise ValueError('Fresh selected milestones 33 or 100 only')
    started = monotonic()
    before, prepared, settings, initial_state, initial_contact, initial_history, source, _ = _start(
        ENTRY, FIRSTSTEP, 'compiled')
    base_inputs = _inputs(prepared, 'compiled')
    batch_kernel = NativeBulkBatch(ROOT / 'tyres/output/reconstruction/native/rf2_bulk_batch.dll')
    batch_inputs = {**base_inputs, 'bulk_batch_kernel': batch_kernel}
    a = b = initial_state
    ca = cb = initial_contact
    ha = hb = initial_history
    start_step = 1
    if resume is not None:
        a, ca, ha, start_step, _, _ = load(
            resume, prepared.state, expected_source=source, count=COUNT)
        b, cb, hb = a, ca, ha
        if not start_step < max_step <= start_step + 100:
            raise ValueError('Bounded resumed milestone required')
    checkpoints = []
    baseline_seconds = batch_seconds = 0.0
    marks = {2, 32, 33, 99, 100} if resume is None else {
        start_step + 1, max_step, (start_step // 32 + 1) * 32}
    for step in range(start_step + 1, max_step + 1):
        tick = monotonic()
        result_a = baseline_step(a, assembly_inputs=base_inputs, gas=prepared.gas,
                                 step_factor=settings['step_factor'],
                                 time_scale=settings['time_scale_s'],
                                 auto_damping=True, goal_load=settings['goal_load_n'],
                                 capture_stages=False)
        baseline_seconds += monotonic() - tick
        tick = monotonic()
        result_b = batch_step(b, assembly_inputs=batch_inputs, gas=prepared.gas,
                              step_factor=settings['step_factor'],
                              time_scale=settings['time_scale_s'],
                              auto_damping=True, goal_load=settings['goal_load_n'],
                              capture_stages=False)
        batch_seconds += monotonic() - tick
        a, b = result_a.state, result_b.state
        ca, cb = result_a.assembly.plane_magnitudes, result_b.assembly.plane_magnitudes
        ma = completion_metric(a.forces, total_mass=before['total_mass'],
                               full_state_count=COUNT, section_count=122,
                               axisymmetric=False)
        mb = completion_metric(b.forces, total_mass=before['total_mass'],
                               full_state_count=COUNT, section_count=122,
                               axisymmetric=False)
        ua = adaptive_update(ha, mean_force=ma.mean_force_norm, ramp=a.ramp,
                             user_dt_multiplier=settings['step_factor'],
                             round_to_int=round)
        ub = adaptive_update(hb, mean_force=mb.mean_force_norm, ramp=b.ramp,
                             user_dt_multiplier=settings['step_factor'],
                             round_to_int=round)
        ha, hb = ua.history, ub.history
        a, b = replace(a, ramp=ua.ramp), replace(b, ramp=ub.ramp)
        if step in marks:
            row = {'step': step, 'phase': 'integration',
                   'refresh_rotations': result_a.refresh_rotations,
                   **_state_equal(a, b, ca, cb, ha, hb)}
            checkpoints.append(row)
            print(json.dumps({k: row[k] for k in ('step', 'phase', 'forces',
                  'positions', 'velocities', 'contact', 'rotations', 'controls')}),
                  flush=True)
            if not all(row[k] for k in ('forces', 'positions', 'velocities',
                                        'contact', 'rotations', 'controls', 'history')):
                break
        if step % 100 == 0 and not ma.complete:
            for getter in (1, 2):
                tick = monotonic()
                a, _, ca = refresh_observation(a, assembly_inputs=base_inputs,
                                               gas=prepared.gas)
                baseline_seconds += monotonic() - tick
                tick = monotonic()
                b, _, cb = _refresh_batch(b, batch_inputs, prepared.gas)
                batch_seconds += monotonic() - tick
                row = {'step': step, 'phase': f'force_getter_{getter}',
                       **_state_equal(a, b, ca, cb, ha, hb)}
                checkpoints.append(row)
                print(json.dumps({k: row[k] for k in ('step', 'phase', 'forces',
                      'positions', 'velocities', 'contact', 'rotations', 'controls')}),
                      flush=True)
                if not all(row[k] for k in ('forces', 'positions', 'velocities',
                                            'contact', 'rotations', 'controls',
                                            'history')):
                    break
    return {'kind': 'case3_wholemesh_batch_verification',
            'source_checkpoint': str(FIRSTSTEP),
            'resume_checkpoint': None if resume is None else str(resume),
            'start_step': start_step, 'last_step': step,
            'baseline_backend': 'per-cell compiled bulk + compiled stages',
            'batch_backend': 'wholemesh compiled bulk + same compiled stages',
            'batch_dll_sha256': batch_kernel.build_report['output_sha256'],
            'checkpoints': checkpoints, 'elapsed_seconds': monotonic() - started,
            'baseline_kernel_seconds': baseline_seconds,
            'batch_kernel_seconds': batch_seconds,
            'measured_step_speedup': baseline_seconds / batch_seconds,
            'all_exact': all(all(row[k] for k in ('forces', 'positions',
                          'velocities', 'contact', 'rotations', 'controls',
                          'history')) for row in checkpoints)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--max-step', type=int, required=True)
    parser.add_argument('--resume', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output path required')
    report = run(args.max_step, args.resume)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'all_exact': report['all_exact'],
                      'elapsed_seconds': report['elapsed_seconds']}, indent=2))


if __name__ == '__main__':
    main()
