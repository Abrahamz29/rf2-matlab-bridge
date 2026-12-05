"""Compare compiled per-cell and whole-mesh Patch contact backends."""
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

from solve_patch_contact_bounded import _records  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test  # noqa: E402
from tyres.reconstruction.qsa_patch_contact_solver import advance_patch_contact  # noqa: E402
from tyres.reconstruction.qsa_patch_batch_backend import refresh_observation_batched  # noqa: E402
from tyres.reconstruction.qsa_relaxation_driver import refresh_observation  # noqa: E402
from tyres.reconstruction.qsa_step_batched import nonaxisymmetric_step as batch_step  # noqa: E402
from tyres.reconstruction.native_bulk import NativeHexForce  # noqa: E402
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch  # noqa: E402
from tyres.reconstruction.native_qsa_stages import NativeQsaStages  # noqa: E402
from tyres.reconstruction.native_sse import load_rsqrtss  # noqa: E402
from tyres.reconstruction.qsa_automated import AdaptiveHistory  # noqa: E402

TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
GRID = ROOT / 'tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le'
CONTROLS = ROOT / 'tyres/output/reconstruction/sport225-patch-step-20261130-41896/source-start-first-force.json'
HISTORY = ROOT / 'tyres/output/reconstruction/sport225-patch-cli-fixture-20261205/history.json'


def _same_values(a, b):
    return all(struct.pack('<d', x) == struct.pack('<d', y)
               for x, y in zip(a, b, strict=True))


def _same_vectors(a, b):
    return all(_same_values(x, y) for x, y in zip(a, b, strict=True))


def _same(progress_a, progress_b):
    a, b = progress_a.state, progress_b.state
    rotations_a = (t.rotation for group in a.bulk_groups for cell in group
                   for t in cell.tetra_records)
    rotations_b = (t.rotation for group in b.bulk_groups for cell in group
                   for t in cell.tetra_records)
    return {'forces': _same_vectors(a.forces, b.forces),
            'positions': _same_vectors(a.positions, b.positions),
            'velocities': _same_vectors(a.velocities, b.velocities),
            'contact': _same_values(progress_a.contact, progress_b.contact),
            'rotations': all(_same_values(x, y) for x, y in
                             zip(rotations_a, rotations_b, strict=True)),
            'controls': (a.ramp == b.ramp and a.damping == b.damping and
                         a.plane_offset == b.plane_offset and
                         a.patch_force == b.patch_force and
                         a.width_parameter == b.width_parameter and
                         a.step_counter == b.step_counter),
            'history': progress_a.history == progress_b.history,
            'getter_calls': progress_a.getter_calls == progress_b.getter_calls}


def compare() -> dict:
    started = monotonic()
    model = load_tgm(TGM).require_valid()
    records, kind = _records(GRID, counts=tuple(len(model.axes[key]) for key in
        ('GaugePressure', 'CarcassTemperature', 'RotationSquared')),
        nodes=len(model.nodes))
    if kind != 'outer_profiles_only':
        raise ValueError('Source Case0 profile-only grid required')
    controls = json.loads(CONTROLS.read_text())['controls']
    history = AdaptiveHistory(**json.loads(HISTORY.read_text()))
    prepared, settings, _ = prepare_patch_source_test(
        model, controls, structural_records=records, case=0, test=0,
        normal=(0.0, 1.0, 0.0))
    folder = ROOT / 'tyres/output/reconstruction/native'
    base_inputs = {**prepared.assembly_inputs,
                   'bulk_force_kernel': NativeHexForce(folder / 'rf2_bulk.dll'),
                   'stage_kernel': NativeQsaStages(folder / 'rf2_qsa_stages.dll'),
                   'rsqrtss': load_rsqrtss(folder / 'rf2_sse.dll')}
    batch = NativeBulkBatch(folder / 'rf2_bulk_batch.dll')
    batch_inputs = {**base_inputs, 'bulk_batch_kernel': batch}
    args = dict(gas=prepared.gas, step_factor=settings['step_factor'],
                time_scale_s=settings['time_scale_s'],
                goal_load_n=settings['goal_load_n'], deadline_seconds=7200.0,
                getters_per_block=2)
    a = b = None
    marks = []
    baseline_seconds = batch_seconds = 0.0
    for limit in (2, 32, 33, 100):
        prev = 0 if a is None else a.steps
        ta = monotonic()
        a = advance_patch_contact(
            prepared.state if a is None else a.state,
            prepared.plane_magnitudes if a is None else a.contact,
            history if a is None else a.history,
            assembly_inputs=base_inputs, steps_done=prev, step_limit=limit,
            force_getter=refresh_observation, **args)
        baseline_seconds += monotonic() - ta
        tb = monotonic()
        b = advance_patch_contact(
            prepared.state if b is None else b.state,
            prepared.plane_magnitudes if b is None else b.contact,
            history if b is None else b.history,
            assembly_inputs=batch_inputs, steps_done=prev, step_limit=limit,
            step_function=batch_step,
            force_getter=refresh_observation_batched, **args)
        batch_seconds += monotonic() - tb
        row = {'step': limit, **_same(a, b),
               'baseline_getter_calls_this_segment': a.getter_calls,
               'batch_getter_calls_this_segment': b.getter_calls}
        marks.append(row)
        print(json.dumps(row), flush=True)
        if not all(row[key] for key in ('forces', 'positions', 'velocities',
                                        'contact', 'rotations', 'controls',
                                        'history', 'getter_calls')):
            break
    return {'kind': 'sport225_patch_case0_test0_batch_verification',
            'input_provenance': 'source Case0 profile with native-seeded structural controls, native inherited Case4 contact controls/history',
            'grid_kind': kind, 'backend_baseline': 'compiled per-cell + compiled stages',
            'backend_batch': 'compiled wholemesh + compiled stages',
            'batch_dll_sha256': batch.build_report['output_sha256'],
            'marks': marks, 'all_exact': all(all(row[key] for key in (
                'forces', 'positions', 'velocities', 'contact', 'rotations',
                'controls', 'history', 'getter_calls')) for row in marks),
            'baseline_seconds': baseline_seconds,
            'batch_seconds': batch_seconds,
            'speedup': baseline_seconds / batch_seconds,
            'elapsed_seconds': monotonic() - started,
            'source_only': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Fresh output path required')
    report = compare()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'all_exact': report['all_exact'],
                      'speedup': report['speedup'],
                      'elapsed_seconds': report['elapsed_seconds']}, indent=2))


if __name__ == '__main__':
    main()
