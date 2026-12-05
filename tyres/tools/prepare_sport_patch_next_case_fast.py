"""Carry a converged Patch test9 into the next case's fresh test0.

This is the native-order controller/history handoff for cases 0..6. The
structural grid and ancestry labels remain exactly those of the parent case.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint import load
from tyres.tools.solve_patch_contact_bounded import _provenance, _records, sha
from tyres.tools.solve_patch_contact_fast_bounded import _fast_provenance


def prepare(*, previous_report: Path, previous_checkpoint: Path,
            parent_batch_checkpoint: Path, tgm: Path, grid: Path,
            controls: Path, history_file: Path, out: Path) -> dict:
    report = json.loads(previous_report.read_text())
    case = report.get('case')
    if (report.get('backend') != 'fast' or report.get('complete') is not True or
            report.get('stopped') != 'converged_block' or
            report.get('test') != 9 or type(case) is not int or
            not 0 <= case <= 5 or report.get('steps', 0) % 100):
        raise ValueError('Converged case 0..5 test9 fast boundary required')
    provenance = report['provenance']
    if (provenance['case'] != case or provenance['test'] != 9 or
            any(provenance[name + '_sha256'] != sha(path) for name, path in
                (('tgm', tgm), ('grid', grid), ('controls', controls),
                 ('history', history_file)))):
        raise ValueError('Previous source input provenance')
    model = load_tgm(tgm).require_valid()
    counts = tuple(len(model.axes[key]) for key in
                   ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(grid, counts=counts, nodes=len(model.nodes))
    base = json.loads(controls.read_text())
    if 'controls' in base:
        base = base['controls']
    prepared, settings, _ = prepare_patch_source_test(
        model, base, structural_records=records, case=case, test=9,
        normal=(0.0, 1.0, 0.0))
    batch = _provenance(
        tgm, grid, controls, history_file,
        grid_origin=provenance['grid_origin'],
        controls_origin=provenance['controls_origin'],
        history_origin=provenance['history_origin'],
        case=case, test=9, plane_offset_m=settings['plane_offset'],
        backend='batch', getters_per_block=provenance['getters_per_block'])
    _, _, _, parent_steps = load(
        parent_batch_checkpoint, prepared.state, expected_provenance=batch)
    expected = _fast_provenance(batch, parent_batch_checkpoint)
    if expected != provenance or report.get('batch_parent_steps') != parent_steps:
        raise ValueError('Fast provenance/batch parent mismatch')
    state, _, history, steps = load(
        previous_checkpoint, prepared.state, expected_provenance=expected)
    if steps != report['steps'] or state.step_counter != steps - 1:
        raise ValueError('Final step mismatch')
    metric = completion_metric(
        state.forces, total_mass=native_total_mass(state.masses),
        full_state_count=len(state.positions), axisymmetric=False)
    if (not metric.complete or metric.combined_error != report['combined_error_n'] or
            metric.threshold != report['threshold_n']):
        raise ValueError('Final force metric not reproduced')
    next_controls = {**base, 'ramp': state.ramp, 'damping': state.damping}
    next_prepared, next_settings, sweep = prepare_patch_source_test(
        model, next_controls, structural_records=records,
        case=case + 1, test=0, normal=(0.0, 1.0, 0.0))
    if (any(any(value != 0.0 for value in force)
            for force in next_prepared.state.forces) or
            any(any(value != 0.0 for value in velocity)
                for velocity in next_prepared.state.velocities) or
            next_prepared.state.step_counter != 0xffffffff):
        raise ValueError('New case must begin with fresh zeroed dynamics')
    if out.exists():
        raise FileExistsError('Fresh next-case entry required')
    out.mkdir(parents=True)
    control_bytes = (json.dumps(next_controls, indent=2, allow_nan=False) + '\n').encode()
    history_bytes = (json.dumps(vars(history), indent=2, allow_nan=False) + '\n').encode()
    (out / 'controls.json').write_bytes(control_bytes)
    (out / 'history.json').write_bytes(history_bytes)
    manifest = {
        'schema': 1, 'previous_case': case, 'previous_test': 9,
        'next_case': case + 1, 'next_test': 0, 'previous_steps': steps,
        'previous_report_sha256': sha(previous_report),
        'handoff_producer_sha256': sha(Path(__file__)),
        'previous_checkpoint_manifest_sha256': sha(previous_checkpoint / 'manifest.json'),
        'parent_batch_manifest_sha256': sha(parent_batch_checkpoint / 'manifest.json'),
        'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
        'controls_sha256': hashlib.sha256(control_bytes).hexdigest(),
        'history_sha256': hashlib.sha256(history_bytes).hexdigest(),
        'next_plane_offset_m': next_settings['plane_offset'],
        'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
        'inherited_ramp': state.ramp, 'inherited_damping': state.damping,
        'inherited_adaptive_counter': history.counter,
        'dynamic_state': 'fresh TGM positions/masses, zero velocities/forces',
        'input_origin': {key: provenance[key] for key in
                         ('grid_origin', 'controls_origin', 'history_origin')},
    }
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('previous-report', 'previous-checkpoint',
                 'parent-batch-checkpoint', 'tgm', 'grid',
                 'controls', 'history', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    result = prepare(
        previous_report=args.previous_report,
        previous_checkpoint=args.previous_checkpoint,
        parent_batch_checkpoint=args.parent_batch_checkpoint,
        tgm=args.tgm, grid=args.grid, controls=args.controls,
        history_file=args.history, out=args.out)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
