"""Create Case7/Test0 entry from a validated singleton equivalence certificate.

Cases2..6 are certified deterministic equivalents of the real Case1 source
trajectory. No Case6 solver report or checkpoint is invented. The actual
Case1/Test9 checkpoint supplies physical state and controller scalars; only
the proven uint32 adaptive counter offset is carried through five cycles.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_patch_force_defaults_v2 import patch_test_forces_v2
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.certify_sport225_patch_singleton_equivalence_v1 import validate_certificate
from tyres.tools.patch_contact_checkpoint import load
from tyres.tools.solve_patch_contact_bounded import _provenance, _records, sha
from tyres.tools.solve_patch_contact_fast_bounded import _fast_provenance
from tyres.tools.solve_patch_contact_fast_block_v3_bounded import block_provenance


def prepare(*, certificate: Path, tgm: Path, grid: Path, out: Path) -> dict:
    cert = validate_certificate(certificate)
    if (cert.get('certified') is not True or
            cert.get('certification_scope') != 'entry_static_and_actual_test0' or
            cert.get('source_only') is not False or
            cert.get('input_origin') != 'source_native_seeded' or
            cert.get('no_new_checkpoints') is not True or
            cert.get('no_new_native_validations') is not True or
            cert.get('tgm_sha256') != sha(tgm) or
            cert.get('grid_sha256') != sha(grid) or
            [row['case'] for row in cert['derived_cases']] != list(range(1, 7)) or
            cert['counter_modulo'] != 4):
        raise ValueError('Validated singleton Case1..6 certificate required')
    case1 = cert['derived_cases'][0]
    case6 = cert['derived_cases'][-1]
    if (case1['actual_source_solver_case'] is not True or
            any(row['actual_source_solver_case'] is not False
                for row in cert['derived_cases'][1:]) or
            case6['cycle_exit_counter'] !=
                (case1['cycle_exit_counter'] + 5 * cert['case1_cycle_steps']) & 0xffffffff or
            case6['cycle_exit_counter'] & 3 != case1['cycle_exit_counter'] & 3):
        raise ValueError('Certified cycle/counter propagation differs')
    spec = json.loads(Path(cert['input_manifest']).read_text())
    rows = [row for row in spec['entries'] if (row['case'], row['test']) == (1, 9)]
    if len(rows) != 1:
        raise ValueError('Exactly one actual Case1/Test9 report required')
    report_path = (ROOT / rows[0]['report']).resolve()
    checkpoint = report_path.with_suffix('.checkpoint')
    series = Path(cert['series_dir'])
    entry = series / 'case1-test9-entry'
    parent_batch = series / 'case1-test9-batch-anchor100.checkpoint'
    migration_fast = series / 'case1-test9-fast-migration200.checkpoint'
    controls, history_file = entry / 'controls.json', entry / 'history.json'
    if (sha(report_path) != cert['base_case1_tests'][-1]['report_sha256'] or
            sha(checkpoint / 'manifest.json') !=
                cert['base_case1_tests'][-1]['checkpoint_manifest_sha256'] or
            sha(entry / 'manifest.json') !=
                cert['base_case1_tests'][-1]['entry_manifest_sha256']):
        raise ValueError('Certified actual Case1/Test9 inputs changed')
    report = json.loads(report_path.read_text())
    model = load_tgm(tgm).require_valid()
    counts = tuple(len(model.axes[key]) for key in
                   ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(grid, counts=counts, nodes=len(model.nodes))
    base = json.loads(controls.read_text())
    if 'controls' in base:
        base = base['controls']
    prepared, settings, _ = prepare_patch_source_test(
        model, base, structural_records=records,
        case=1, test=9, normal=(0., 1., 0.))
    origins = {key: report['provenance'][key] for key in
               ('grid_origin', 'controls_origin', 'history_origin')}
    if any(value != 'source_native_seeded' for value in origins.values()):
        raise ValueError('Case1 report ancestry differs')
    batch = _provenance(tgm, grid, controls, history_file,
        grid_origin=origins['grid_origin'],
        controls_origin=origins['controls_origin'],
        history_origin=origins['history_origin'], case=1, test=9,
        plane_offset_m=settings['plane_offset'], backend='batch',
        getters_per_block=2)
    load(parent_batch, prepared.state, expected_provenance=batch)
    fast = _fast_provenance(batch, parent_batch)
    load(migration_fast, prepared.state, expected_provenance=fast)
    expected = block_provenance(fast, migration_fast)
    if report['provenance'] != expected:
        raise ValueError('Case1/Test9 original Block V3 provenance differs')
    state, _, history, steps = load(checkpoint, prepared.state,
                                    expected_provenance=expected)
    metric = completion_metric(state.forces,
        total_mass=native_total_mass(state.masses),
        full_state_count=len(state.positions), axisymmetric=False)
    if (report.get('backend'), report.get('case'), report.get('test'),
            report.get('complete'), report.get('stopped'), steps,
            state.step_counter, metric.complete,
            metric.combined_error, metric.threshold) != (
            'fast_block_v3', 1, 9, True, 'converged_block',
            report['steps'], report['steps'] - 1, True,
            report['combined_error_n'], report['threshold_n']):
        raise ValueError('Case1/Test9 physical convergence differs')
    if history.counter != case1['cycle_exit_counter']:
        raise ValueError('Case1/Test9 adaptive counter differs from certificate')
    derived_history = replace(history, counter=case6['cycle_exit_counter'])
    next_controls = {**base, 'ramp': state.ramp, 'damping': state.damping}
    next_prepared, next_settings, sweep = prepare_fixed_force_patch_source_test(
        model, next_controls, structural_records=records,
        case=7, test=0, normal=(0., 1., 0.))
    if (any(any(x != 0. for x in row) for row in
            (*next_prepared.state.forces, *next_prepared.state.velocities)) or
            next_prepared.state.step_counter != 0xffffffff or
            tuple(next_prepared.state.patch_force) !=
                (-patch_test_forces_v2(model)[0], 0.0)):
        raise ValueError('Certified Case7 must start with fresh fixed-force dynamics')
    if out.exists():
        raise FileExistsError('Fresh V5 certified entry required')
    out.mkdir(parents=True)
    control_bytes = (json.dumps(next_controls, indent=2,
        allow_nan=False) + '\n').encode()
    history_bytes = (json.dumps(vars(derived_history), indent=2,
        allow_nan=False) + '\n').encode()
    (out / 'controls.json').write_bytes(control_bytes)
    (out / 'history.json').write_bytes(history_bytes)
    result = {'schema': 1, 'entry_derivation': 'certified_equivalence',
        'next_case': 7, 'next_test': 0,
        'previous_case': 1, 'previous_test': 9,
        'previous_backend': 'fast_block_v3', 'previous_steps': steps,
        'previous_report': str(report_path),
        'previous_checkpoint': str(checkpoint),
        'previous_report_sha256': sha(report_path),
        'previous_checkpoint_manifest_sha256': sha(checkpoint / 'manifest.json'),
        'previous_parent_batch_manifest_sha256':
            sha(parent_batch / 'manifest.json'),
        'previous_migration_fast_manifest_sha256':
            sha(migration_fast / 'manifest.json'),
        'certificate_path': str(certificate.resolve()),
        'certification_sha256': sha(certificate),
        'certified_cases': list(range(2, 7)),
        'base_case1_exit_counter': history.counter,
        'derived_case6_exit_counter': derived_history.counter,
        'handoff_producer_sha256': sha(Path(__file__)),
        'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
        'controls_sha256': hashlib.sha256(control_bytes).hexdigest(),
        'history_sha256': hashlib.sha256(history_bytes).hexdigest(),
        'next_plane_offset_m': next_settings['plane_offset'],
        'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
        'fixed_force_defaults_n': list(patch_test_forces_v2(model)),
        'initial_patch_force_n': list(next_prepared.state.patch_force),
        'inherited_ramp': state.ramp, 'inherited_damping': state.damping,
        'inherited_adaptive_counter': derived_history.counter,
        'dynamic_state': 'fresh TGM positions/masses, zero velocities/forces',
        'input_origin': origins}
    (out / 'manifest.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('certificate', 'tgm', 'grid', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(prepare(certificate=a.certificate, tgm=a.tgm,
                             grid=a.grid, out=a.out), indent=2))


if __name__ == '__main__':
    main()
