"""Replay linked R1 caller-tail ring integration from captured coupling output."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'reconstruction'))
from runtime_rigid_ring import RigidRingState, _validate
from runtime_ring_frame import ring_frame_step

from analyze_r1_linked_wear_motion import load


def triples(data: bytes, off: int, n: int = 3) -> tuple:
    return struct.unpack_from('<' + str(n) + 'd', data, off)


def state(data: bytes) -> RigidRingState:
    if len(data) != 0x158:
        raise ValueError('Complete ring body required')
    result = RigidRingState(
        position=triples(data, 0x40), velocity=triples(data, 0x28),
        orientation=triples(data, 0x90, 9),
        momentum=triples(data, 0x110),
        angular_velocity=triples(data, 0xe0),
        inverse_mass=triples(data, 0x58, 1)[0],
        principal_inertia=triples(data, 0x140),
        inverse_principal_inertia=triples(data, 0xf8),
        inverse_world_inertia=triples(data, 0x60, 6),
        rotation_counter=struct.unpack_from('<I', data, 0xd8)[0])
    _validate(result)
    return result


def compare(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    dt = before['realtime_controller']['single_step_dt']
    if not math.isfinite(dt) or dt <= 0 or dt != 1 / before[
            'realtime_controller']['sample_rate']:
        raise ValueError('Gated caller timestep')
    runtime, thread = manifest['runtime'], manifest['thread']
    reports = []
    for step in range(1, manifest['motion']['runtime_steps'] + 1):
        a_meta, a = load(folder, step, 'frame_enter', runtime, thread)
        b_meta, b = load(folder, step, 'frame_leave', runtime, thread)
        _, post_gas = load(folder, step, 'gas_leave', runtime, thread)
        _, leave_runtime = load(folder, step, 'runtime_leave', runtime, thread)
        tail = post_gas['runtime_header'][0xf60:0xf68]
        if (len(tail) != 8 or tail != leave_runtime['runtime_header'][0xf60:0xf68]):
            raise ValueError('Principal inertia tail changed across frame phase')
        if (a_meta['frame'], a_meta['acceleration']) != (
                b_meta['frame'], b_meta['acceleration']):
            raise ValueError('Frame caller pointer changed')
        start, native = state(a['ring_body'] + tail), state(b['ring_body'] + tail)
        mass = triples(a['ring_body'], 8, 1)[0]
        moments = tuple(triples(a['sector_moments'], i * 0x60 + 0x20)
                        for i in range(8))
        acceleration = triples(a['external_acceleration'], 0)
        enabled = bool(a['ring_flags'][2])
        force, torque = triples(a['ring_body'], 0x10), triples(
            a['ring_body'], 0x128)
        replay = ring_frame_step(
            start, dt, force, torque, enabled=enabled, mass=mass,
            sector_first_moments=moments,
            external_acceleration=acceleration)
        predicted = dict(vars(replay.state), force=replay.force,
                         torque=replay.torque)
        expected = dict(vars(native), force=triples(b['ring_body'], 0x10),
                        torque=triples(b['ring_body'], 0x128))
        fields = {}
        exact = total = 0
        for key in predicted:
            x = predicted[key] if isinstance(predicted[key], tuple) else (
                predicted[key],)
            y = expected[key] if isinstance(expected[key], tuple) else (
                expected[key],)
            if len(x) != len(y):
                raise ValueError('Ring field shape')
            errors = tuple(u - v for u, v in zip(x, y))
            if not all(map(math.isfinite, errors)):
                raise ValueError('Nonfinite ring comparison')
            exact += sum(u == v for u, v in zip(x, y))
            total += len(x)
            fields[key] = dict(max_abs_error=max(map(abs, errors)),
                               exact=sum(u == v for u, v in zip(x, y)),
                               count=len(x))
        reports.append(dict(step=step, exact_scalars=exact,
                            total_scalars=total,
                            max_abs_error=max(x['max_abs_error']
                                              for x in fields.values()),
                            fields=fields,
                            external_acceleration=acceleration,
                            enabled=enabled))
    return dict(capture=str(folder), dt_s=dt,
                dt_basis='idle controller 1/sample_rate; native drift spill not '
                         'captured in this recorder',
                reports=reports,
                total_exact_scalars=sum(x['exact_scalars'] for x in reports),
                total_scalars=sum(x['total_scalars'] for x in reports),
                max_abs_error=max(x['max_abs_error'] for x in reports),
                boundary='Source ring frame from native post-coupling input; '
                         'collision and force producer still separate')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False))
    print(json.dumps({key: result[key] for key in (
        'total_exact_scalars','total_scalars','max_abs_error')}, indent=2))
