"""Start Sport225 Case0 from source controls and run exactly 100 axisym steps.

Construction inputs are only TGM, explicit constructor scenario, and the
source calibration report. Old NativeIdle-bound checkpoints are never loaded.
Optional oracle/reference inputs are read after the trajectory has completed.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from derive_sport_case0_idle_controls import build, compare_to_idle, TGM, SCENARIO
from predict_sport_case0_first4 import prepare_case0_entry
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update, prepare_structural_test
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.qsa_replay_checkpoint import active_source_paths, runtime_identity
from tyres.tools.run_qsa_relaxation import write_checkpoint

CALIBRATION = ROOT / 'tyres/output/reconstruction/sport225-case0-source-time-calibration-pure-20261205-v2.json'
COUNT, ACTIVE, SECTIONS = 11956, 98, 122


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vectors_sha(values) -> str:
    packed = b''.join(struct.pack('<3d', *row) for row in values)
    return hashlib.sha256(packed).hexdigest()


def run(tgm: Path, scenario: Path, calibration: Path,
        out: Path, *, native_idle: Path | None = None,
        reference_first4: Path | None = None,
        reference100: Path | None = None) -> dict:
    if out.exists() or out.with_suffix('.checkpoint').exists():
        raise FileExistsError('Fresh source report/checkpoint required')
    started = monotonic()
    seed = build(tgm, scenario, calibration)
    model = load_tgm(tgm).require_valid()
    settings = seed['case0_controls']
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    state, contact = prepare_case0_entry(prepared)
    if (len(state.positions) != COUNT or len(contact) != COUNT or
            native_total_mass(state.masses) != seed['source_total_mass_kg']):
        raise ValueError('Unexpected source Case0 dimensions/mass')
    history = AdaptiveHistory(**seed['initial_adaptive_history'])
    start = {'positions_sha256': vectors_sha(state.positions),
             'velocities_sha256': vectors_sha(state.velocities),
             'forces_sha256': vectors_sha(state.forces),
             'contact_sha256': hashlib.sha256(
                 struct.pack(f'<{COUNT}d', *contact)).hexdigest(),
             'step_counter': state.step_counter,
             'history': asdict(history)}
    assembly = {**prepared.assembly_inputs,
                'bulk_topology': AxisymmetricBulkTopology.prepare(
                    state.bulk_groups, COUNT)}
    rows = []
    for step in range(1, 101):
        result = axisymmetric_step(
            state, assembly_inputs=assembly, gas=prepared.gas,
            step_factor=settings['step_factor'],
            time_scale=settings['time_scale_s'],
            previous_plane_magnitudes=contact, auto_damping=True,
            goal_load=settings['goal_load_n'], capture_stages=False,
            _validated=step > 1)
        state, contact = result.state, result.assembly.plane_magnitudes
        metric = completion_metric(state.forces[:ACTIVE],
                                   total_mass=seed['source_total_mass_kg'],
                                   full_state_count=COUNT,
                                   section_count=SECTIONS, axisymmetric=True)
        observation = adaptive_update(
            history, mean_force=metric.mean_force_norm, ramp=state.ramp,
            user_dt_multiplier=settings['step_factor'], round_to_int=round)
        history = observation.history
        state = replace(state, ramp=observation.ramp)
        if step in (1, 4, 33, 100):
            rows.append({'step': step, 'step_counter': state.step_counter,
                         'positions_sha256': vectors_sha(state.positions),
                         'velocities_sha256': vectors_sha(state.velocities),
                         'forces_sha256': vectors_sha(state.forces),
                         'active_forces_sha256': vectors_sha(state.forces[:ACTIVE]),
                         'contact_sha256': hashlib.sha256(
                             struct.pack(f'<{COUNT}d', *contact)).hexdigest(),
                         'ramp': state.ramp, 'damping': state.damping,
                         'plane_offset': state.plane_offset,
                         'mean_force_norm': metric.mean_force_norm,
                         'combined_error_n': metric.combined_error,
                         'adaptive_history': asdict(history),
                         'refresh_rotations': result.refresh_rotations})
    checkpoint = out.with_suffix('.checkpoint')
    checkpoint.mkdir(parents=True)
    state_path = checkpoint / 'state.json.gz'
    control_path = checkpoint / 'control.json'
    seed_raw = json.dumps(seed, sort_keys=True, separators=(',', ':'),
                          allow_nan=False).encode()
    seed_sha = hashlib.sha256(seed_raw).hexdigest()
    write_checkpoint(state_path, state, iteration=100,
                     source_sha256=model.sha256, settings_sha256=seed_sha,
                     observation_mode='sport_case0_source_idle100')
    controls = {'contact': list(contact), 'adaptive_history': asdict(history),
                'steps': 100, 'display_counter': seed['initial_display_counter'],
                'seed_sha256': seed_sha}
    control_path.write_text(json.dumps(controls, separators=(',', ':'),
                                       allow_nan=False) + '\n')
    source_paths = set(active_source_paths(ROOT))
    source_paths.update(ROOT / 'tyres/tools' / name for name in
                        ('run_sport_case0_source_idle100.py',
                         'derive_sport_case0_idle_controls.py',
                         'calibrate_sport_case0_source_time.py',
                         'sport_case0_calibration_provenance.py',
                         'predict_sport_case0_first4.py'))
    provenance = {
        'tgm_sha256': model.sha256,
        'scenario_sha256': sha(scenario),
        'calibration_report_sha256': sha(calibration),
        'seed_sha256': seed_sha,
        'native_idle_used_to_build': False,
        'runtime': runtime_identity(),
        'source_files': {p.relative_to(ROOT).as_posix(): sha(p)
                         for p in sorted(source_paths)},
    }
    manifest = {'schema': 1, 'state_sha256': sha(state_path),
                'control_sha256': sha(control_path), 'provenance': provenance}
    (checkpoint / 'manifest.json').write_text(
        json.dumps(manifest, indent=2) + '\n')
    report = {'kind': 'sport225_case0_source_idle100', 'steps': 100,
              'initial': start, 'selected_steps': rows,
              'checkpoint_manifest_sha256': sha(checkpoint / 'manifest.json'),
              'provenance': provenance, 'elapsed_seconds': monotonic() - started,
              'fixed_pressure_moles_inactive': True,
              'initial_gas_moles': settings['gas']['moles']}
    # Oracle reads are strictly after the source computation and checkpoint.
    if native_idle is not None:
        report['native_idle_comparison'] = compare_to_idle(seed, native_idle)
    if reference_first4 is not None:
        reference = json.loads(reference_first4.read_text())
        if reference['identity']['tgm_sha256'] != model.sha256:
            raise ValueError('Reference first-four TGM mismatch')
        reference_cases = reference['prediction']['cases'] if 'prediction' in reference \
            else reference['cases']
        report['first4_source_reference_sha256'] = sha(reference_first4)
        report['first4_reference_comparison'] = {
            str(row['step']): {
                key: row[key] == reference_cases[row['step']-1][key]
                for key in ('positions_sha256', 'velocities_sha256',
                            'forces_sha256', 'active_forces_sha256',
                            'ramp', 'damping', 'plane_offset',
                            'mean_force_norm', 'adaptive_history',
                            'refresh_rotations')}
            for row in rows if row['step'] in (1, 4)}
    if reference100 is not None:
        reference = json.loads(reference100.read_text())
        if reference['identity']['tgm_sha256'] != model.sha256:
            raise ValueError('Reference100 TGM mismatch')
        prior = next(row for row in reference['trend'] if row['step'] == 100)
        current = rows[-1]
        report['source100_reference_sha256'] = sha(reference100)
        report['source100_reference_comparison'] = {
            key: current[key] == prior[key]
            for key in ('ramp', 'damping', 'adaptive_history')}
        report['source100_reference_comparison'].update({
            'combined_error_n': current['combined_error_n'] == prior['combined_error'],
            'mean_force_norm': current['mean_force_norm'] == prior['mean_force_norm']})
    out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tgm', type=Path, default=TGM)
    parser.add_argument('--scenario', type=Path, default=SCENARIO)
    parser.add_argument('--calibration', type=Path, default=CALIBRATION)
    parser.add_argument('--native-idle', type=Path)
    parser.add_argument('--reference-first4', type=Path)
    parser.add_argument('--reference100', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    report = run(args.tgm, args.scenario, args.calibration, args.out,
                 native_idle=args.native_idle,
                 reference_first4=args.reference_first4,
                 reference100=args.reference100)
    print(json.dumps({'steps': report['steps'],
                      'elapsed_seconds': report['elapsed_seconds'],
                      'first4_reference_comparison':
                          report.get('first4_reference_comparison'),
                      'source100_reference_comparison':
                          report.get('source100_reference_comparison')}))


if __name__ == '__main__':
    main()
