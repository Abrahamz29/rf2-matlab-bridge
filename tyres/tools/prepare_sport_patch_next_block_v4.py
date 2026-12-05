"""Carry genuine Case6/Test9 or V4 success to fresh fixed-force Patch setup."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_force_defaults_v2 import patch_test_forces_v2
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint import load
from tyres.tools.solve_patch_contact_bounded import _provenance, _records, sha
from tyres.tools.solve_patch_contact_fast_bounded import _fast_provenance
from tyres.tools.solve_patch_contact_fast_block_v3_bounded import block_provenance
from tyres.tools.solve_patch_contact_fast_block_v4_bounded import v4_provenance


def prepare(*, previous_report: Path, previous_checkpoint: Path,
            previous_entry: Path | None, previous_parent_batch: Path | None,
            previous_migration_fast: Path | None, tgm: Path, grid: Path,
            controls: Path, history_file: Path, out: Path) -> dict:
    report = json.loads(previous_report.read_text())
    case, test, backend = (report.get('case'), report.get('test'),
                           report.get('backend'))
    if (type(case) is not int or type(test) is not int or
            report.get('complete') is not True or
            report.get('stopped') != 'converged_block' or
            report.get('steps', 0) % 100):
        raise ValueError('True completed Patch test boundary required')
    if (case, test, backend) == (6, 9, 'fast_block_v3'):
        next_case, next_test = 7, 0
    elif backend == 'fast_block_v4' and case in range(7, 11) and test in range(10):
        next_case, next_test = ((case + 1, 0) if test == 9
                                else (case, test + 1))
        if next_case > 10:
            raise ValueError('Case10/Test9 ends the source Patch series')
    else:
        raise ValueError('Only Case6/Test9 V3 or Case7..10 V4 predecessor')
    provenance = report['provenance']
    if any(provenance[name + '_sha256'] != sha(path) for name, path in
           (('tgm', tgm), ('grid', grid), ('controls', controls),
            ('history', history_file))):
        raise ValueError('Previous input hashes differ')
    model = load_tgm(tgm).require_valid()
    counts = tuple(len(model.axes[key]) for key in
                   ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(grid, counts=counts,
                          nodes=len(geometry_from_tgm(model)))
    base = json.loads(controls.read_text())
    if 'controls' in base:
        base = base['controls']
    if backend == 'fast_block_v3':
        if previous_parent_batch is None or previous_migration_fast is None:
            raise ValueError('V3 predecessor needs Batch/Fast parent paths')
        prepared, settings, _ = prepare_patch_source_test(model, base,
            structural_records=records, case=case, test=test,
            normal=(0., 1., 0.))
        batch = _provenance(tgm, grid, controls, history_file,
            grid_origin=provenance['grid_origin'],
            controls_origin=provenance['controls_origin'],
            history_origin=provenance['history_origin'], case=case, test=test,
            plane_offset_m=settings['plane_offset'], backend='batch',
            getters_per_block=2)
        load(previous_parent_batch, prepared.state,
             expected_provenance=batch)
        fast = _fast_provenance(batch, previous_parent_batch)
        load(previous_migration_fast, prepared.state,
             expected_provenance=fast)
        expected = block_provenance(fast, previous_migration_fast)
    else:
        if previous_entry is None:
            raise ValueError('V4 predecessor entry path required')
        prepared, settings, _ = prepare_fixed_force_patch_source_test(
            model, base, structural_records=records, case=case, test=test,
            normal=(0., 1., 0.))
        expected = v4_provenance(tgm=tgm, grid=grid,
            entry=previous_entry, case=case, test=test,
            plane_offset_m=settings['plane_offset'])
    if expected != provenance:
        raise ValueError('Predecessor implementation/source provenance differs')
    state, _, history, steps = load(previous_checkpoint, prepared.state,
                                    expected_provenance=expected)
    if steps != report['steps'] or state.step_counter != steps - 1:
        raise ValueError('Predecessor step mismatch')
    metric = completion_metric(state.forces,
        total_mass=native_total_mass(state.masses),
        full_state_count=len(state.positions), axisymmetric=False)
    if (not metric.complete or
            metric.combined_error != report['combined_error_n'] or
            metric.threshold != report['threshold_n']):
        raise ValueError('Predecessor metric does not reproduce')
    next_controls = {**base, 'ramp': state.ramp, 'damping': state.damping}
    next_prepared, next_settings, sweep = prepare_fixed_force_patch_source_test(
        model, next_controls, structural_records=records,
        case=next_case, test=next_test, normal=(0., 1., 0.))
    if (any(any(x != 0. for x in row) for row in
            (*next_prepared.state.forces, *next_prepared.state.velocities)) or
            next_prepared.state.step_counter != 0xffffffff):
        raise ValueError('New case/test must have fresh zero dynamics')
    if out.exists():
        raise FileExistsError('Fresh V4 entry required')
    out.mkdir(parents=True)
    control_bytes = (json.dumps(next_controls, indent=2,
        allow_nan=False) + '\n').encode()
    history_bytes = (json.dumps(vars(history), indent=2,
        allow_nan=False) + '\n').encode()
    (out / 'controls.json').write_bytes(control_bytes)
    (out / 'history.json').write_bytes(history_bytes)
    result = {'schema': 1, 'previous_case': case, 'previous_test': test,
        'previous_backend': backend, 'previous_steps': steps,
        'next_case': next_case, 'next_test': next_test,
        'previous_report': str(previous_report.resolve()),
        'previous_checkpoint': str(previous_checkpoint.resolve()),
        'previous_report_sha256': sha(previous_report),
        'previous_checkpoint_manifest_sha256':
            sha(previous_checkpoint / 'manifest.json'),
        'previous_parent_batch_manifest_sha256':
            sha(previous_parent_batch / 'manifest.json')
                if previous_parent_batch else None,
        'previous_migration_fast_manifest_sha256':
            sha(previous_migration_fast / 'manifest.json')
                if previous_migration_fast else None,
        'previous_entry_manifest_sha256':
            sha(previous_entry / 'manifest.json') if previous_entry else None,
        'handoff_producer_sha256': sha(Path(__file__)),
        'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
        'controls_sha256': hashlib.sha256(control_bytes).hexdigest(),
        'history_sha256': hashlib.sha256(history_bytes).hexdigest(),
        'next_plane_offset_m': next_settings['plane_offset'],
        'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
        'fixed_force_defaults_n': list(patch_test_forces_v2(model)),
        'initial_patch_force_n': list(next_prepared.state.patch_force),
        'inherited_ramp': state.ramp,
        'inherited_damping': state.damping,
        'inherited_adaptive_counter': history.counter,
        'dynamic_state': 'fresh TGM positions/masses, zero velocities/forces',
        'input_origin': {key: provenance[key] for key in
            ('grid_origin', 'controls_origin', 'history_origin')}}
    (out / 'manifest.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('previous-report', 'previous-checkpoint', 'tgm', 'grid',
                 'controls', 'history', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    for name in ('previous-entry', 'previous-parent-batch',
                 'previous-migration-fast'):
        p.add_argument('--' + name, type=Path)
    a = p.parse_args()
    print(json.dumps(prepare(previous_report=a.previous_report,
        previous_checkpoint=a.previous_checkpoint,
        previous_entry=a.previous_entry,
        previous_parent_batch=a.previous_parent_batch,
        previous_migration_fast=a.previous_migration_fast,
        tgm=a.tgm, grid=a.grid, controls=a.controls,
        history_file=a.history, out=a.out), indent=2))


if __name__ == '__main__':
    main()
