"""Carry a converged Fast/Block Patch test to the next fresh test/case."""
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
from tyres.tools.solve_patch_contact_fast_block_v3_bounded import block_provenance


def prepare(*, previous_report: Path, previous_checkpoint: Path,
            parent_batch_checkpoint: Path, migration_parent_fast: Path | None,
            tgm: Path, grid: Path, controls: Path, history_file: Path,
            out: Path) -> dict:
    report = json.loads(previous_report.read_text())
    case, test = report.get('case'), report.get('test')
    if (report.get('backend') not in ('fast', 'fast_block_v3') or
            report.get('complete') is not True or
            report.get('stopped') != 'converged_block' or
            type(case) is not int or case not in range(7) or
            type(test) is not int or test not in range(10) or
            report.get('steps', 0) % 100):
        raise ValueError('Converged Case0..6 Fast/Block boundary required')
    next_case, next_test = (case + 1, 0) if test == 9 else (case, test + 1)
    if next_case > 6:
        raise ValueError('V3 handoff ends at Case6/Test9')
    provenance = report['provenance']
    if any(provenance[name + '_sha256'] != sha(path) for name, path in
           (('tgm', tgm), ('grid', grid), ('controls', controls),
            ('history', history_file))):
        raise ValueError('Patch input hash differs')
    model = load_tgm(tgm).require_valid()
    counts = tuple(len(model.axes[key]) for key in
                   ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    records, _ = _records(grid, counts=counts, nodes=len(model.nodes))
    base = json.loads(controls.read_text())
    if 'controls' in base:
        base = base['controls']
    prepared, settings, _ = prepare_patch_source_test(model, base,
        structural_records=records, case=case, test=test,
        normal=(0., 1., 0.))
    batch = _provenance(tgm, grid, controls, history_file,
        grid_origin=provenance['grid_origin'],
        controls_origin=provenance['controls_origin'],
        history_origin=provenance['history_origin'], case=case, test=test,
        plane_offset_m=settings['plane_offset'], backend='batch',
        getters_per_block=provenance['getters_per_block'])
    _, _, _, batch_steps = load(parent_batch_checkpoint, prepared.state,
                                expected_provenance=batch)
    fast = _fast_provenance(batch, parent_batch_checkpoint)
    if report['backend'] == 'fast':
        if provenance != fast:
            raise ValueError('Old Fast provenance differs')
        expected = fast
    else:
        if migration_parent_fast is None:
            raise ValueError('Block predecessor needs original Fast migration parent')
        _, _, _, fast_steps = load(migration_parent_fast, prepared.state,
                                   expected_provenance=fast)
        expected = block_provenance(fast, migration_parent_fast)
        if report.get('migration_parent_fast_steps') != fast_steps or \
                provenance != expected:
            raise ValueError('Block migration lineage differs')
    state, _, history, steps = load(previous_checkpoint, prepared.state,
                                    expected_provenance=expected)
    if steps != report['steps'] or state.step_counter != steps - 1:
        raise ValueError('Previous checkpoint step differs')
    metric = completion_metric(state.forces,
        total_mass=native_total_mass(state.masses),
        full_state_count=len(state.positions), axisymmetric=False)
    if (not metric.complete or
            metric.combined_error != report['combined_error_n'] or
            metric.threshold != report['threshold_n']):
        raise ValueError('Final metric does not reproduce')
    next_controls = {**base, 'ramp': state.ramp, 'damping': state.damping}
    next_prepared, next_settings, sweep = prepare_patch_source_test(model,
        next_controls, structural_records=records, case=next_case,
        test=next_test, normal=(0., 1., 0.))
    if (any(any(x != 0. for x in row) for row in
            (*next_prepared.state.forces, *next_prepared.state.velocities)) or
            next_prepared.state.step_counter != 0xffffffff):
        raise ValueError('Next test must start with fresh zero dynamics')
    if out.exists():
        raise FileExistsError('Fresh entry folder required')
    out.mkdir(parents=True)
    control_bytes = (json.dumps(next_controls, indent=2,
        allow_nan=False) + '\n').encode()
    history_bytes = (json.dumps(vars(history), indent=2,
        allow_nan=False) + '\n').encode()
    (out / 'controls.json').write_bytes(control_bytes)
    (out / 'history.json').write_bytes(history_bytes)
    result = {'schema': 1, 'previous_case': case, 'previous_test': test,
        'next_case': next_case, 'next_test': next_test,
        'previous_backend': report['backend'], 'previous_steps': steps,
        'previous_report_sha256': sha(previous_report),
        'previous_checkpoint_manifest_sha256':
            sha(previous_checkpoint / 'manifest.json'),
        'parent_batch_manifest_sha256':
            sha(parent_batch_checkpoint / 'manifest.json'),
        'migration_parent_fast_manifest_sha256':
            sha(migration_parent_fast / 'manifest.json')
                if migration_parent_fast is not None else None,
        'handoff_producer_sha256': sha(Path(__file__)),
        'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
        'controls_sha256': hashlib.sha256(control_bytes).hexdigest(),
        'history_sha256': hashlib.sha256(history_bytes).hexdigest(),
        'next_plane_offset_m': next_settings['plane_offset'],
        'nominal_deflection_step_m': sweep['nominal_deflection_step_m'],
        'inherited_ramp': state.ramp, 'inherited_damping': state.damping,
        'inherited_adaptive_counter': history.counter,
        'dynamic_state': 'fresh TGM positions/masses, zero velocities/forces',
        'input_origin': {key: provenance[key] for key in
                         ('grid_origin', 'controls_origin', 'history_origin')}}
    (out / 'manifest.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('previous-report', 'previous-checkpoint',
                 'parent-batch-checkpoint', 'tgm', 'grid',
                 'controls', 'history', 'out'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--migration-parent-fast', type=Path)
    a = p.parse_args()
    print(json.dumps(prepare(previous_report=a.previous_report,
        previous_checkpoint=a.previous_checkpoint,
        parent_batch_checkpoint=a.parent_batch_checkpoint,
        migration_parent_fast=a.migration_parent_fast, tgm=a.tgm,
        grid=a.grid, controls=a.controls, history_file=a.history,
        out=a.out), indent=2))


if __name__ == '__main__':
    main()
