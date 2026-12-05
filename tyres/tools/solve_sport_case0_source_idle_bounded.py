"""Resume the source-only Sport225 Case0 trajectory from its verified step-100 seed.

Each invocation creates a new, hash-bound checkpoint. It never mutates its parent.
Completion is recognized only at a native 1000-step test boundary.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]

from derive_sport_case0_idle_controls import build, TGM, SCENARIO
from run_sport_case0_source_idle100 import CALIBRATION, COUNT, ACTIVE, SECTIONS, vectors_sha
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update, prepare_structural_test
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_display import update_axisymmetric_display
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.qsa_replay_checkpoint import active_source_paths, runtime_identity
from tyres.tools.run_qsa_relaxation import read_checkpoint, write_checkpoint

SOURCE100 = ROOT / 'tyres/output/reconstruction/sport225-case0-source-idle100-pure-20261205-v3.checkpoint'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verified_files() -> dict[str, str]:
    paths = set(active_source_paths(ROOT))
    paths.update(ROOT / 'tyres/tools' / name for name in (
        'solve_sport_case0_source_idle_bounded.py',
        'run_sport_case0_source_idle100.py',
        'derive_sport_case0_idle_controls.py',
        'calibrate_sport_case0_source_time.py',
        'sport_case0_calibration_provenance.py',
        'predict_sport_case0_first4.py'))
    return {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(paths)}


def load_parent(folder: Path, prepared, seed: dict, model, source_files: dict):
    manifest_path = folder / 'manifest.json'
    if manifest_path.stat().st_size > 32768:
        raise ValueError('Parent manifest size')
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('schema') != 1:
        raise ValueError('Parent schema')
    state_path, control_path = folder / 'state.json.gz', folder / 'control.json'
    if state_path.stat().st_size > 30_000_000 or control_path.stat().st_size > 500_000:
        raise ValueError('Parent size')
    if sha(state_path) != manifest['state_sha256'] or sha(control_path) != manifest['control_sha256']:
        raise ValueError('Parent file hash')
    prov = manifest['provenance']
    seed_raw = json.dumps(seed, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    seed_sha = hashlib.sha256(seed_raw).hexdigest()
    if (prov['tgm_sha256'] != model.sha256 or prov['scenario_sha256'] != sha(SCENARIO)
            or prov['calibration_report_sha256'] != sha(CALIBRATION)
            or prov['seed_sha256'] != seed_sha or prov['native_idle_used_to_build'] is not False
            or prov['runtime'] != runtime_identity()):
        raise ValueError('Source seed provenance')
    for relative, digest in prov['source_files'].items():
        path = ROOT / relative
        if not path.is_file() or sha(path) != digest:
            raise ValueError(f'Parent source changed: {relative}')
    if folder != SOURCE100 and (prov.get('bounded_source_files') != source_files or
            prov.get('root_source100_manifest_sha256') != sha(SOURCE100 / 'manifest.json')):
        raise ValueError('Bounded solver provenance')
    control = json.loads(control_path.read_text())
    steps = control['steps']
    if not isinstance(steps, int) or not 100 <= steps <= 30000:
        raise ValueError('Step bounds')
    history = AdaptiveHistory(**control['adaptive_history'])
    if history.counter != steps or len(control['contact']) != COUNT:
        raise ValueError('Control shape')
    mode = 'sport_case0_source_idle100' if folder == SOURCE100 else 'sport_case0_source_idle_bounded'
    state, iteration = read_checkpoint(state_path, prepared.state,
        source_sha256=model.sha256, settings_sha256=seed_sha, observation_mode=mode)
    if iteration != steps or state.step_counter != (steps - 1) & 0xffffffff:
        raise ValueError('State step counter')
    return state, tuple(control['contact']), history, steps, control['display_counter'], manifest


def run(parent: Path, out: Path, *, seconds: float, max_steps: int) -> dict:
    if not 1 <= seconds <= 300 or not 100 <= max_steps <= 30000:
        raise ValueError('Bounded deadline/step limit')
    checkpoint = out.with_suffix('.checkpoint')
    if out.exists() or checkpoint.exists():
        raise FileExistsError('Fresh output required')
    started = monotonic()
    seed = build(TGM, SCENARIO, CALIBRATION)
    model = load_tgm(TGM).require_valid()
    settings = seed['case0_controls']
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    if native_total_mass(prepared.state.masses) != seed['source_total_mass_kg']:
        raise ValueError('Source mass mismatch')
    source_files = verified_files()
    state, contact, history, steps, display_counter, parent_manifest = load_parent(
        parent, prepared, seed, model, source_files)
    if max_steps < steps:
        raise ValueError('Target before parent')
    assembly = {**prepared.assembly_inputs, 'bulk_topology':
        AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)}
    rows = []
    complete = False
    while steps < max_steps and monotonic() - started < seconds:
        result = axisymmetric_step(state, assembly_inputs=assembly, gas=prepared.gas,
            step_factor=settings['step_factor'], time_scale=settings['time_scale_s'],
            previous_plane_magnitudes=contact, auto_damping=True,
            goal_load=settings['goal_load_n'], capture_stages=False, _validated=True)
        state, contact = result.state, result.assembly.plane_magnitudes
        steps += 1
        metric = completion_metric(state.forces[:ACTIVE],
            total_mass=seed['source_total_mass_kg'], full_state_count=COUNT,
            section_count=SECTIONS, axisymmetric=True)
        observation = adaptive_update(history, mean_force=metric.mean_force_norm,
            ramp=state.ramp, user_dt_multiplier=settings['step_factor'], round_to_int=round)
        history = observation.history
        state = replace(state, ramp=observation.ramp)
        if steps in (101, 104) or steps % 100 == 0:
            rows.append({'step': steps, 'step_counter': state.step_counter,
                'positions_sha256': vectors_sha(state.positions),
                'velocities_sha256': vectors_sha(state.velocities),
                'forces_sha256': vectors_sha(state.forces),
                'combined_error_n': metric.combined_error, 'threshold_n': metric.threshold,
                'mean_force_norm': metric.mean_force_norm, 'ramp': state.ramp,
                'damping': state.damping, 'adaptive_history': asdict(history),
                'refresh_rotations': result.refresh_rotations})
        if steps % 1000 == 0:
            if metric.complete:
                complete = True
                break
            display = update_axisymmetric_display(state, symmetric=True,
                counter=display_counter, profile_count=49, layer_count=2,
                section_count=SECTIONS)
            state, display_counter = display.state, display.counter
    checkpoint.mkdir(parents=True)
    state_path, control_path = checkpoint / 'state.json.gz', checkpoint / 'control.json'
    seed_raw = json.dumps(seed, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    seed_sha = hashlib.sha256(seed_raw).hexdigest()
    write_checkpoint(state_path, state, iteration=steps, source_sha256=model.sha256,
        settings_sha256=seed_sha, observation_mode='sport_case0_source_idle_bounded')
    control = {'contact': list(contact), 'adaptive_history': asdict(history),
        'steps': steps, 'display_counter': display_counter, 'seed_sha256': seed_sha}
    control_path.write_text(json.dumps(control, separators=(',', ':'), allow_nan=False) + '\n')
    provenance = {**parent_manifest['provenance'], 'bounded_source_files': source_files,
        'root_source100_manifest_sha256': sha(SOURCE100 / 'manifest.json'),
        'parent_manifest_sha256': sha(parent / 'manifest.json'),
        'native_idle_used_to_build': False}
    manifest = {'schema': 1, 'state_sha256': sha(state_path),
        'control_sha256': sha(control_path), 'provenance': provenance}
    (checkpoint / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    latest = completion_metric(state.forces[:ACTIVE],
        total_mass=seed['source_total_mass_kg'], full_state_count=COUNT,
        section_count=SECTIONS, axisymmetric=True)
    report = {'kind': 'sport225_case0_source_idle_bounded', 'parent': str(parent),
        'parent_manifest_sha256': sha(parent / 'manifest.json'),
        'checkpoint_manifest_sha256': sha(checkpoint / 'manifest.json'),
        'steps': steps, 'complete': complete, 'latest': asdict(latest),
        'display_counter': display_counter, 'selected_steps': rows,
        'elapsed_seconds': monotonic() - started,
        'native_idle_used_to_build': False}
    out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--parent', type=Path, default=SOURCE100)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--seconds', type=float, default=240)
    parser.add_argument('--max-steps', type=int, default=30000)
    args = parser.parse_args()
    report = run(args.parent.resolve(), args.out.resolve(),
                 seconds=args.seconds, max_steps=args.max_steps)
    print(json.dumps({key: report[key] for key in ('steps', 'complete',
                                                   'latest', 'elapsed_seconds')}))


if __name__ == '__main__':
    main()
