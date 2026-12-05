"""Compose source R1 ring/body coupling directly into caller-tail integration.

Captured kinematics, inertias, hub state and prepared spring coefficients remain
explicit inputs. This comparison does not generate the preceding contact force.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'reconstruction'))
from runtime_ring_coupling import CoupledBody, ring_body_coupling
from runtime_ring_frame import ring_frame_step

from analyze_r1_linked_wear_motion import load
from compare_r1_linked_ring_frame import state, triples


def body(data: bytes) -> CoupledBody:
    if len(data) < 0x140:
        raise ValueError('Complete coupled kinematic body required')
    return CoupledBody(position=triples(data, 0x40),
                       velocity=triples(data, 0x28),
                       orientation=triples(data, 0x90, 9),
                       angular_velocity=triples(data, 0xe0),
                       force=triples(data, 0x10), torque=triples(data, 0x128))


def fields(actual, expected, path='') -> dict:
    if isinstance(actual, dict):
        if actual.keys() != expected.keys():
            raise ValueError('Comparison field mismatch')
        result = {}
        for key in actual:
            result.update(fields(actual[key], expected[key], path + '.' + key))
        return result
    if isinstance(actual, (tuple, list)):
        if len(actual) != len(expected):
            raise ValueError('Comparison vector size mismatch')
        result = {}
        for i, (a, b) in enumerate(zip(actual, expected)):
            result.update(fields(a, b, path + f'[{i}]'))
        return result
    if actual is None:
        if expected is not None:
            raise ValueError('Null coupled-body mismatch')
        return {}
    if not math.isfinite(actual) or not math.isfinite(expected):
        raise ValueError('Finite comparison values required')
    return {path: dict(source=actual, native=expected, error=actual - expected,
                       bitwise_equal=struct.pack('<d', actual) ==
                       struct.pack('<d', expected))}


def replay_step(folder: Path, step: int, *, incoming_ring=None,
                incoming_sector_heat=None, incoming_rigid_state=None,
                incoming_coefficients=None, incoming_stiffness=None,
                incoming_damping=None, incoming_sector_first_moments=None,
                incoming_mass=None):
    """Return source coupling and source frame results without native reloading.

    Optional upstream force/pose and sector-heat outputs are consumed by the
    source coupling itself, rather than only checked against captured inputs.
    """
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    if not 1 <= step <= manifest['motion']['runtime_steps']:
        raise ValueError('Captured runtime step required')
    runtime, thread = manifest['runtime'], manifest['thread']
    dt = before['realtime_controller']['single_step_dt']
    if not math.isfinite(dt) or dt <= 0 or dt != 1 / before[
            'realtime_controller']['sample_rate']:
        raise ValueError('Explicit positive caller timestep required')
    a_meta, a = load(folder, step, 'coupling_enter', runtime, thread)
    b_meta, b = load(folder, step, 'coupling_leave', runtime, thread)
    _, frame_in = load(folder, step, 'frame_enter', runtime, thread)
    _, frame_out = load(folder, step, 'frame_leave', runtime, thread)
    _, gas_out = load(folder, step, 'gas_leave', runtime, thread)
    _, runtime_out = load(folder, step, 'runtime_leave', runtime, thread)
    if a_meta['coupled_body'] != b_meta['coupled_body']:
        raise ValueError('Coupled-body identity changed within phase')
    if b['ring_body'] != frame_in['ring_body']:
        raise ValueError('Coupling output does not precede captured frame input')
    ring = body(a['ring_body']) if incoming_ring is None else incoming_ring
    hub = body(a['coupled_body']) if 'coupled_body' in a else None
    sector_heat = (tuple(triples(a['sector_moments'], 0x58 + i * 0x60, 1)[0]
                         for i in range(8)) if incoming_sector_heat is None
                   else tuple(incoming_sector_heat))
    coefficients = (struct.unpack('<12f', a['ring_coefficients'])
                    if incoming_coefficients is None else tuple(incoming_coefficients))
    spring_damper = struct.unpack('<12d', a['coupling_coefficients'])
    if hub is None and 'damping_power' not in a:
        raise ValueError('Null-body no-op needs captured previous damping power')
    # With a non-null hub the source overwrites power before using it. This
    # recorder revision omitted the optional old/output power label.
    previous_power = (triples(a['damping_power'], 0, 1)[0]
                      if 'damping_power' in a else 0.0)
    replay = ring_body_coupling(
        ring, hub, dt=dt, coefficients12=coefficients,
        stiffness6=(spring_damper[:6] if incoming_stiffness is None
                    else tuple(incoming_stiffness)),
        damping6=(spring_damper[6:] if incoming_damping is None
                  else tuple(incoming_damping)),
        sector_heat=sector_heat,
        previous_damping_power=previous_power)
    expected = dict(ring=asdict(body(b['ring_body'])),
                    body=asdict(body(b['coupled_body']))
                    if 'coupled_body' in b else None,
                    sector_heat=tuple(triples(b['sector_moments'],
                                             0x58 + i * 0x60, 1)[0]
                                      for i in range(8)))
    actual = dict(ring=asdict(replay.ring),
                  body=asdict(replay.body) if replay.body else None,
                  sector_heat=replay.sector_heat)
    if 'damping_power' in b:
        expected['damping_power'] = triples(b['damping_power'], 0, 1)[0]
        actual['damping_power'] = replay.damping_power
    coupling_fields = fields(actual, expected)
    tail = gas_out['runtime_header'][0xf60:0xf68]
    if len(tail) != 8 or tail != runtime_out['runtime_header'][0xf60:0xf68]:
        raise ValueError('Principal inertia tail changed during frame phase')
    prepared = (state(frame_in['ring_body'] + tail) if incoming_rigid_state is None
                else incoming_rigid_state)
    # Coupling preserves kinematics but its force/torque are generated here.
    # Keep unrelated momentum and inertia explicitly captured at this boundary.
    prepared = replace(prepared, position=replay.ring.position,
                       velocity=replay.ring.velocity,
                       orientation=replay.ring.orientation,
                       angular_velocity=replay.ring.angular_velocity)
    frame = ring_frame_step(
        prepared, dt, replay.ring.force, replay.ring.torque,
        enabled=bool(frame_in['ring_flags'][2]),
        mass=(triples(frame_in['ring_body'], 8, 1)[0]
              if incoming_mass is None else incoming_mass),
        sector_first_moments=(tuple(triples(frame_in['sector_moments'],
                                           i * 0x60 + 0x20) for i in range(8))
                              if incoming_sector_first_moments is None
                              else tuple(incoming_sector_first_moments)),
        external_acceleration=triples(frame_in['external_acceleration'], 0))
    frame_fields = fields(dict(state=asdict(frame.state), force=frame.force,
                               torque=frame.torque),
                          dict(state=asdict(state(frame_out['ring_body'] + tail)),
                               force=triples(frame_out['ring_body'], 0x10),
                               torque=triples(frame_out['ring_body'], 0x128)))
    return replay, frame, dict(step=step, coupling_fields=coupling_fields,
                               frame_fields=frame_fields,
                               damping_power_observed='damping_power' in b,
                               incoming_ring_override=incoming_ring is not None,
                               incoming_heat_override=incoming_sector_heat is not None,
                               incoming_rigid_override=incoming_rigid_state is not None,
                               incoming_coefficients_override=incoming_coefficients is not None,
                               incoming_stiffness_override=incoming_stiffness is not None,
                               incoming_damping_override=incoming_damping is not None,
                               incoming_sector_first_moments_override=
                                   incoming_sector_first_moments is not None,
                               incoming_mass_override=incoming_mass is not None)


def compare(folder: Path) -> dict:
    manifest_path = folder / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    rows = []
    for step in range(1, manifest['motion']['runtime_steps'] + 1):
        _, _, result = replay_step(folder, step)
        for phase in ('coupling', 'frame'):
            values = result[phase + '_fields'].values()
            result[phase] = dict(exact_scalars=sum(v['bitwise_equal'] for v in values),
                                 total_scalars=len(result[phase + '_fields']),
                                 max_abs_error=max(abs(v['error']) for v in values))
        rows.append(result)
    return dict(capture=str(folder), rows=rows,
                manifest_sha256=hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
                boundary='Source ring/body coupling outputs feed source caller-tail '
                         'integration directly. Contact forces, hub state, motion, '
                         'inertias and prepared coefficients remain captured inputs.',
                dt_basis='idle controller 1/sample_rate, not a captured drift spill')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    report = compare(a.capture)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps([dict(step=r['step'], coupling=r['coupling'], frame=r['frame'])
                      for r in report['rows']], indent=2))
