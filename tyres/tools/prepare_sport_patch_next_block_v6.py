"""Carry a genuine converged V6 fixed-force Patch test to its successor."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_patch_force_defaults_v2 import patch_test_forces_v2
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint_v6 import load
from tyres.tools.solve_patch_contact_bounded import _records, sha
from tyres.tools.solve_patch_contact_fast_block_v6_bounded import v6_provenance


def prepare(*, previous_report: Path, previous_checkpoint: Path,
            previous_entry: Path, tgm: Path, grid: Path, out: Path) -> dict:
    report = json.loads(previous_report.read_text())
    case, test = report.get('case'), report.get('test')
    if (type(case) is not int or case not in range(7, 11) or
            type(test) is not int or test not in range(10) or
            report.get('backend') != 'fast_block_v6' or
            report.get('complete') is not True or
            report.get('stopped') != 'converged_block' or
            report.get('steps', 0) % 100):
        raise ValueError('Real completed V6 Patch test required')
    next_case, next_test = ((case + 1, 0) if test == 9
                            else (case, test + 1))
    if next_case > 10:
        raise ValueError('Case10/Test9 ends the source Patch series')
    prior_manifest = json.loads((previous_entry / 'manifest.json').read_text())
    certificate_path = Path(prior_manifest['certificate_path'])
    if sha(certificate_path) != prior_manifest['certification_sha256']:
        raise ValueError('Previous entry certificate changed')
    root_migration = (Path(report['migration_path'])
                      if report.get('migration_path') else
                      Path(prior_manifest['root_migration_path']))
    root_migration_manifest = root_migration / 'manifest.json'
    if (not root_migration.resolve().is_relative_to(ROOT) or
            root_migration_manifest.stat().st_size > 65536 or
            (prior_manifest.get('root_migration_manifest_sha256') is not None and
             prior_manifest['root_migration_manifest_sha256'] !=
                sha(root_migration_manifest))):
        raise ValueError('Root V6 migration identity differs')
    controls = previous_entry / 'controls.json'
    history_file = previous_entry / 'history.json'
    model = load_tgm(tgm).require_valid()
    counts = tuple(len(model.axes[key]) for key in
                   ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(grid, counts=counts, nodes=len(model.nodes))
    base = json.loads(controls.read_text())
    if 'controls' in base:
        base = base['controls']
    prepared, settings, _ = prepare_fixed_force_patch_source_test(
        model, base, structural_records=records,
        case=case, test=test, normal=(0., 1., 0.))
    expected = v6_provenance(tgm=tgm, grid=grid, entry=previous_entry,
                             case=case, test=test,
                             plane_offset_m=settings['plane_offset'],
                             migration=root_migration if prior_manifest[
                                 'entry_derivation'] == 'certified_equivalence'
                                 else None)
    if report['provenance'] != expected:
        raise ValueError('Previous V6 implementation provenance differs')
    state, _, history, steps = load(previous_checkpoint, prepared.state,
                                    expected_provenance=expected)
    metric = completion_metric(state.forces,
        total_mass=native_total_mass(state.masses),
        full_state_count=len(state.positions), axisymmetric=False)
    if (steps != report['steps'] or state.step_counter != steps - 1 or
            not metric.complete or
            metric.combined_error != report['combined_error_n'] or
            metric.threshold != report['threshold_n']):
        raise ValueError('Previous V6 physical completion differs')
    next_controls = {**base, 'ramp': state.ramp, 'damping': state.damping}
    next_prepared, next_settings, sweep = prepare_fixed_force_patch_source_test(
        model, next_controls, structural_records=records,
        case=next_case, test=next_test, normal=(0., 1., 0.))
    if (any(any(x != 0. for x in row) for row in
            (*next_prepared.state.forces, *next_prepared.state.velocities)) or
            next_prepared.state.step_counter != 0xffffffff):
        raise ValueError('Next V6 test must start with fresh zero dynamics')
    if out.exists():
        raise FileExistsError('Fresh V6 successor entry required')
    out.mkdir(parents=True)
    control_bytes = (json.dumps(next_controls, indent=2,
        allow_nan=False) + '\n').encode()
    history_bytes = (json.dumps(vars(history), indent=2,
        allow_nan=False) + '\n').encode()
    (out / 'controls.json').write_bytes(control_bytes)
    (out / 'history.json').write_bytes(history_bytes)
    result = {'schema': 1, 'entry_derivation': 'real_v6_predecessor',
        'next_case': next_case, 'next_test': next_test,
        'previous_case': case, 'previous_test': test,
        'previous_backend': 'fast_block_v6', 'previous_steps': steps,
        'previous_report': str(previous_report.resolve()),
        'previous_checkpoint': str(previous_checkpoint.resolve()),
        'previous_entry': str(previous_entry.resolve()),
        'previous_report_sha256': sha(previous_report),
        'previous_checkpoint_manifest_sha256':
            sha(previous_checkpoint / 'manifest.json'),
        'previous_entry_manifest_sha256':
            sha(previous_entry / 'manifest.json'),
        'certificate_path': str(certificate_path.resolve()),
        'certification_sha256': sha(certificate_path),
        'root_migration_path': str(root_migration.resolve()),
        'root_migration_manifest_sha256': sha(root_migration_manifest),
        'handoff_producer_sha256': sha(Path(__file__)),
        'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
        'controls_sha256': hashlib.sha256(control_bytes).hexdigest(),
        'history_sha256': hashlib.sha256(history_bytes).hexdigest(),
        'next_plane_offset_m': next_settings['plane_offset'],
        'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
        'fixed_force_defaults_n': list(patch_test_forces_v2(model)),
        'initial_patch_force_n': list(next_prepared.state.patch_force),
        'inherited_ramp': state.ramp, 'inherited_damping': state.damping,
        'inherited_adaptive_counter': history.counter,
        'dynamic_state': 'fresh TGM positions/masses, zero velocities/forces',
        'input_origin': prior_manifest['input_origin']}
    (out / 'manifest.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('previous-report', 'previous-checkpoint',
                 'previous-entry', 'tgm', 'grid', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(prepare(previous_report=a.previous_report,
        previous_checkpoint=a.previous_checkpoint, previous_entry=a.previous_entry,
        tgm=a.tgm, grid=a.grid, out=a.out), indent=2))


if __name__ == '__main__':
    main()
