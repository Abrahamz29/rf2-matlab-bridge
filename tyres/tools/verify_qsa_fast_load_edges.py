"""Exercise fixed tangential loads, feedback, spin and counter wrap in fast QSA."""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
import verify_sport_patch_batch as fixture
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend


def compare():
    model = fixture.load_tgm(fixture.TGM).require_valid()
    records, _ = fixture._records(fixture.GRID, counts=tuple(len(model.axes[k])
        for k in ('GaugePressure', 'CarcassTemperature', 'RotationSquared')),
        nodes=len(model.nodes))
    controls = json.loads(fixture.CONTROLS.read_text())['controls']
    prepared, settings, _ = fixture.prepare_patch_source_test(
        model, controls, structural_records=records, case=0, test=0,
        normal=(0., 1., 0.))
    folder = ROOT / 'tyres/output/reconstruction/native'
    cases = (
        ('positive_fixed_x', (5000., 0.), {}),
        ('negative_fixed_x', (-5000., 0.), {}),
        ('positive_fixed_z', (0., 5000.), {}),
        ('negative_fixed_z', (0., -5000.), {}),
        ('spin_force_torque', (730., -125.), dict(angular_speed=123.4,
             rotational_blend=.37, selected_force=(-100., 300., 200.),
             selected_torque=(73., -128., 29.))),
        ('position_feedback', (0., 0.), dict(target_x=.002, target_z=-.003)),
    )
    rows = []
    for label, patch, loads in cases:
        shared = {**prepared.assembly_inputs, **loads,
            'stage_kernel': fixture.NativeQsaStages(folder / 'rf2_qsa_stages.dll')}
        baseline = {**shared,
            'bulk_batch_kernel': fixture.NativeBulkBatch(folder / 'rf2_bulk_batch.dll')}
        inputs = {**shared,
            'bulk_batch_kernel': fixture.NativeBulkBatch(folder / 'rf2_bulk_batch.dll')}
        state = replace(prepared.state, patch_force=patch,
                        width_parameter=0., step_counter=0xffffffff, ramp=.9999)
        fast = FastQsaBackend(folder / 'rf2_qsa_fast.dll',
                              state=state, assembly_inputs=inputs)
        args = dict(gas=prepared.gas, step_factor=settings['step_factor'],
                    time_scale=settings['time_scale_s'], auto_damping=True,
                    goal_load=settings['goal_load_n'], capture_stages=False)
        a = fixture.batch_step(state, assembly_inputs=baseline, **args)
        b = fast.step(state, assembly_inputs=inputs, **args)
        row = dict(case=label,
            forces=fixture._same_vectors(a.state.forces, b.state.forces),
            positions=fixture._same_vectors(a.state.positions, b.state.positions),
            velocities=fixture._same_vectors(a.state.velocities, b.state.velocities),
            contact=fixture._same_values(a.assembly.plane_magnitudes, b.assembly.plane_magnitudes),
            reciprocals=fixture._same_values(a.assembly.reciprocals, b.assembly.reciprocals),
            feedback=a.assembly.feedback == b.assembly.feedback,
            bulk_groups=a.state.bulk_groups == b.state.bulk_groups,
            controls=(a.state.step_counter, a.state.ramp, a.state.damping,
                      a.state.patch_force, a.state.width_parameter, a.state.plane_offset,
                      a.effective_dt) == (
                      b.state.step_counter, b.state.ramp, b.state.damping,
                      b.state.patch_force, b.state.width_parameter, b.state.plane_offset,
                      b.effective_dt))
        row['all_exact'] = all(value for key, value in row.items() if key != 'case')
        rows.append(row)
        print(json.dumps(row), flush=True)
    return dict(rows=rows, all_exact=all(row['all_exact'] for row in rows),
                scope='Arithmetic/backend parity on explicit constructed states; no new native Case7-10 trajectory claim')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', required=True, type=Path)
    args = p.parse_args()
    if args.out.exists():
        p.error('Fresh output path required')
    result = compare()
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'all_exact': result['all_exact']}))
