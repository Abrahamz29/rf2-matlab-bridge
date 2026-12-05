"""Replay ModMode996bd0 13-trial time calibration from Sport225 source mesh.

No native snapshot enters the computation. The optional target scalar is used
only after the source trials, to report their comparison.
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
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_calibration import calibrate
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_relaxation import force_residual
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.tgm_input import load_tgm
from derive_sport_case0_idle_controls import build, TGM, SCENARIO
from sport_case0_calibration_provenance import inventory

FAST = ROOT / 'tyres/output/reconstruction/native/rf2_qsa_fast.dll'
INITIAL_TIME = struct.unpack('<d', struct.pack('<Q', 0x3ea77cf44765195f))[0]


def run(tgm_path: Path, scenario_path: Path, fast_path: Path) -> dict:
    if fast_path.resolve() != FAST.resolve():
        raise ValueError('Pinned FastQsaBackend binary required for this provenance')
    started = monotonic()
    seed = build(tgm_path, scenario_path)
    model = load_tgm(tgm_path).require_valid()
    base = seed['idle_controls']
    controls = {
        'axisymmetric': False, 'damping': base['damping'],
        'fixed_pressure': True, 'pressure_pa': base['gas']['pressure_pa'],
        'carcass_temperature_k': base['carcass_temperature_k'],
        'angular_speed_rad_s': base['angular_speed_rad_s'],
        'plane_normal': tuple(base['plane_normal']),
        'plane_offset': base['plane_offset'], 'ramp': base['ramp'],
        'time_scale_s': INITIAL_TIME,
    }
    geometry = geometry_from_tgm(model)
    prepared_cache = {}
    fast_cache = {}
    fast_inputs_cache = {}
    bulk_batch = NativeBulkBatch(fast_path.with_name('rf2_bulk_batch.dll'))

    def prepared_for(current):
        temperature = current['carcass_temperature_k']
        if temperature not in prepared_cache:
            settings = dict(base)
            settings.update(carcass_temperature_k=temperature,
                            angular_speed_rad_s=current['angular_speed_rad_s'],
                            plane_normal=list(current['plane_normal']),
                            plane_offset=current['plane_offset'])
            settings['gas'] = {**base['gas'],
                               'fixed_pressure': current['fixed_pressure'],
                               'pressure_pa': current['pressure_pa']}
            prepared_cache[temperature] = prepare_source_state(
                model, settings, axisymmetric=False)
        return prepared_cache[temperature]

    def prepare(current):
        prepared = prepared_for(current)
        state = prepared.state
        return replace(state, forces=((0., 0., 0.),) * len(state.positions),
                       velocities=((0., 0., 0.),) * len(state.positions),
                       ramp=current['ramp'], damping=current['damping'],
                       plane_offset=current['plane_offset'],
                       step_counter=0xffffffff)

    def backend(current, state):
        temperature = current['carcass_temperature_k']
        if temperature not in fast_cache:
            prepared = prepared_for(current)
            fast_inputs_cache[temperature] = {
                **prepared.assembly_inputs, 'bulk_batch_kernel': bulk_batch}
            fast_cache[temperature] = FastQsaBackend(
                fast_path, state=state,
                assembly_inputs=fast_inputs_cache[temperature])
        return fast_cache[temperature], prepared_for(current), fast_inputs_cache[temperature]

    def evaluate(state, current, *, recalculate):
        if recalculate:
            fast, prepared, inputs = backend(current, state)
            state, _, _ = fast.observe(
                state, assembly_inputs=inputs,
                gas=prepared.gas)
        return state, force_residual(state.forces)

    def advance(state, current):
        fast, prepared, inputs = backend(current, state)
        result = fast.step(
            state, assembly_inputs=inputs,
            gas=prepared.gas, step_factor=base['step_factor'],
            time_scale=current['time_scale_s'], auto_damping=True,
            goal_load=base['goal_load_n'])
        state = result.state
        return state, {**current, 'ramp': state.ramp,
                       'damping': state.damping,
                       'plane_offset': state.plane_offset}

    calibration = calibrate(
        controls, tuple(node.outer for node in geometry),
        prepare=prepare, evaluate=evaluate, advance=advance)
    return {
        'kind': 'sport225_source_time_calibration',
        'tgm_sha256': model.sha256,
        'scenario_sha256': seed['scenario_sha256'],
        'calibrator_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'search_schedule_sha256': hashlib.sha256(
            (ROOT / 'tyres/reconstruction/qsa_calibration.py').read_bytes()).hexdigest(),
        'fast_backend_sha256': hashlib.sha256(
            (ROOT / 'tyres/reconstruction/qsa_fast_backend.py').read_bytes()).hexdigest(),
        'fast_binary_sha256': hashlib.sha256(fast_path.read_bytes()).hexdigest(),
        'physics_provenance': inventory(ROOT),
        'initial_constructor_time_s': INITIAL_TIME,
        'source_calibrated_time_s': calibration.timestep,
        'trials': [asdict(trial) for trial in calibration.trials],
        'elapsed_seconds': monotonic() - started,
        'native_idle_used_to_calculate': False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tgm', type=Path, default=TGM)
    parser.add_argument('--scenario', type=Path, default=SCENARIO)
    parser.add_argument('--fast', type=Path, default=FAST)
    parser.add_argument('--native-time', type=float,
                        help='Optional read-only oracle scalar for comparison')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh report required')
    report = run(args.tgm, args.scenario, args.fast)
    if args.native_time is not None:
        report['native_time_comparison'] = {
            'value': args.native_time,
            'exact_f64': struct.pack('<d', args.native_time) ==
                         struct.pack('<d', report['source_calibrated_time_s']),
            'delta_s': report['source_calibrated_time_s'] - args.native_time,
        }
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'source_calibrated_time_s': report['source_calibrated_time_s'],
                      'elapsed_seconds': report['elapsed_seconds'],
                      'comparison': report.get('native_time_comparison')}))


if __name__ == '__main__':
    main()
