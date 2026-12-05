"""Prepare next Patch test controls from a converged prior source checkpoint.

Fresh TGM node state is created by the downstream solver. Only ramp, damping
and global adaptive history cross the successful native-order test boundary.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from solve_patch_contact_bounded import _records, _provenance  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass  # noqa: E402
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402
from tyres.tools.patch_contact_checkpoint import load  # noqa: E402


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(*, previous_report: Path, previous_checkpoint: Path,
            tgm: Path, grid: Path, controls: Path, history_file: Path,
            out: Path) -> dict:
    report = json.loads(previous_report.read_text())
    if (report.get('complete') is not True or
            report.get('stopped') != 'converged_block' or
            report.get('steps', 0) % 100 != 0 or
            report.get('case') not in range(11) or
            report.get('test') not in range(9)):
        raise ValueError('Successful prior Patch test at a complete block required')
    provenance = report['provenance']
    if (provenance['tgm_sha256'] != sha(tgm) or
            provenance['grid_sha256'] != sha(grid) or
            provenance['controls_sha256'] != sha(controls) or
            provenance['history_sha256'] != sha(history_file)):
        raise ValueError('Prior Patch source inputs differ')
    model = load_tgm(tgm).require_valid()
    counts = tuple(len(model.axes[key]) for key in
                   ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(grid, counts=counts, nodes=len(model.nodes))
    base = json.loads(controls.read_text())
    if 'controls' in base:
        base = base['controls']
    prepared, settings, _ = prepare_patch_source_test(
        model, base, structural_records=records, case=report['case'],
        test=report['test'], normal=(0.0, 1.0, 0.0))
    expected = _provenance(
        tgm, grid, controls, history_file,
        grid_origin=provenance['grid_origin'],
        controls_origin=provenance['controls_origin'],
        history_origin=provenance['history_origin'],
        case=report['case'], test=report['test'],
        plane_offset_m=settings['plane_offset'],
        backend=provenance['backend'],
        getters_per_block=provenance['getters_per_block'])
    if expected != provenance:
        raise ValueError('Prior implementation/backend provenance differs')
    state, _, history, steps = load(
        previous_checkpoint, prepared.state, expected_provenance=expected)
    if steps != report['steps'] or state.step_counter != steps - 1:
        raise ValueError('Prior successful checkpoint step differs')
    metric = completion_metric(
        state.forces, total_mass=native_total_mass(state.masses),
        full_state_count=len(state.positions), axisymmetric=False)
    if (not metric.complete or
            metric.combined_error != report['combined_error_n'] or
            metric.threshold != report['threshold_n']):
        raise ValueError('Prior checkpoint fails its reported convergence metric')
    new_controls = {**base, 'ramp': state.ramp, 'damping': state.damping}
    # Native 99f260 sets fixed-pressure flag +0x40=1 for Patch tests.
    # Its post-solve moles update is guarded by flag==0, so gas bookkeeping
    # stays inherited here; pressure/temperature are assigned for the new
    # test by prepare_patch_source_test.
    next_prepared, next_settings, sweep = prepare_patch_source_test(
        model, new_controls, structural_records=records,
        case=report['case'], test=report['test'] + 1,
        normal=(0.0, 1.0, 0.0))
    if (any(any(value != 0.0 for value in force)
            for force in next_prepared.state.forces) or
            any(any(value != 0.0 for value in velocity)
                for velocity in next_prepared.state.velocities) or
            next_prepared.state.step_counter != 0xffffffff):
        raise ValueError('Next Patch test must start with fresh zeroed dynamics')
    if out.exists():
        raise FileExistsError('Fresh next-test output folder required')
    out.mkdir(parents=True)
    controls_bytes = (json.dumps(new_controls, indent=2, allow_nan=False) + '\n').encode()
    history_bytes = (json.dumps(vars(history), indent=2, allow_nan=False) + '\n').encode()
    (out / 'controls.json').write_bytes(controls_bytes)
    (out / 'history.json').write_bytes(history_bytes)
    manifest = {'schema': 1, 'case': report['case'],
                'previous_test': report['test'], 'next_test': report['test'] + 1,
                'previous_steps': steps, 'previous_report_sha256': sha(previous_report),
                'previous_checkpoint_manifest_sha256': sha(previous_checkpoint / 'manifest.json'),
                'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
                'controls_sha256': hashlib.sha256(controls_bytes).hexdigest(),
                'history_sha256': hashlib.sha256(history_bytes).hexdigest(),
                'next_plane_offset_m': next_settings['plane_offset'],
                'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
                'inherited_ramp': state.ramp, 'inherited_damping': state.damping,
                'inherited_adaptive_counter': history.counter,
                'dynamic_state': 'fresh TGM positions/masses, zero velocities/forces',
                'input_origin': {key: provenance[key] for key in
                                 ('grid_origin', 'controls_origin', 'history_origin')}}
    (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous-report', type=Path, required=True)
    parser.add_argument('--previous-checkpoint', type=Path, required=True)
    parser.add_argument('--tgm', type=Path, required=True)
    parser.add_argument('--grid', type=Path, required=True)
    parser.add_argument('--controls', type=Path, required=True)
    parser.add_argument('--history', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = prepare(previous_report=args.previous_report,
                     previous_checkpoint=args.previous_checkpoint,
                     tgm=args.tgm, grid=args.grid, controls=args.controls,
                     history_file=args.history, out=args.out)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
