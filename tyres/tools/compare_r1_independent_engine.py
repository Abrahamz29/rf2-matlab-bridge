"""Compare four native R1 steps, then run the source engine for twelve more."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from compare_r1_linked_ring_coupling import body
from compare_r1_linked_ring_frame import state as decode_ring
from runtime_r1_engine import from_capture_setup, advance, straight_hub_motion


def _masked_pool(source: bytes, native: bytes, valid_logs: frozenset[int]):
    exact = total = 0
    for i in range(504):
        at = i * 0x108
        end = 0x108 if i in valid_logs else 0x100
        for offset in range(end):
            total += 1
            exact += source[at + offset] == native[at + offset]
    return exact, total


def _bitwise_floats(a, b) -> bool:
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(_bitwise_floats(x, y)
                                        for x, y in zip(a, b))
    if isinstance(a, int):
        return a == b
    return struct.pack('<d', a) == struct.pack('<d', b)


def compare(folder: Path, *, total_steps=16) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    if manifest['motion']['runtime_steps'] != 4:
        raise ValueError('Pinned four-step native oracle required')
    scene, state = from_capture_setup(folder)
    runtime, thread = manifest['runtime'], manifest['thread']
    rows = []
    for step in range(1, 5):
        _, native_hub = load(folder, step, 'coupling_enter', runtime, thread)
        state, source = advance(scene, state, body(native_hub['coupled_body']),
                                scene.force.dt)
        _, native_force = load(folder, step, 'force_leave', runtime, thread)
        _, native_gas = load(folder, step, 'gas_leave', runtime, thread)
        _, native_frame = load(folder, step, 'runtime_leave', runtime, thread)
        force_header = native_force['runtime_header']
        frame_header = native_frame['runtime_header']
        gas_header = native_gas['runtime_header']
        pool_exact, pool_total = _masked_pool(
            state.pool, native_force['pool'], state.written_log_indices)
        native_active = tuple((struct.unpack_from('<Q', native_force['active'], i * 8)[0] -
                               scene.force.pool_address) // 0x108
                              for i in range(len(native_force['active']) // 8))
        native_ring = decode_ring(frame_header[0xe10:0xf68])
        ring_fields = {key: _bitwise_floats(value, getattr(native_ring, key))
                       for key, value in asdict(state.ring).items()}
        gas_source = (state.gas.volume_m3, state.gas.amount_mol,
                      state.gas.temperature_k, state.gas.absolute_pressure_pa)
        gas_native = struct.unpack_from('<4d', gas_header, 0x12b0)
        row = dict(step=step,
                   source_force_exact=_bitwise_floats(source['force'],
                       struct.unpack_from('<3d', force_header, 0xe20)),
                   source_torque_exact=_bitwise_floats(source['torque'],
                       struct.unpack_from('<3d', force_header, 0xf38)),
                   masked_pool_exact=pool_exact, masked_pool_total=pool_total,
                   active_exact=state.active == native_active,
                   cache_allocation_exact=state.cache['allocation'] ==
                                          native_force['cache_records'],
                   cache_permutation_exact=struct.pack('<' +
                       str(len(state.cache['permutation'])) + 'H',
                       *state.cache['permutation']) == native_force['cache_indices'],
                   left_exact=state.sides['left'] == native_gas['left'],
                   right_exact=state.sides['right'] == native_gas['right'],
                   gas_exact=sum(_bitwise_floats(a, b)
                                 for a, b in zip(gas_source, gas_native)),
                   ring_exact=sum(ring_fields.values()),
                   ring_fields=len(ring_fields),
                   written_log_slots=len(state.written_log_indices),
                   source_removal_scratch_policy='call_local_zero_seed_previous_leave_unused')
        if (not row['source_force_exact'] or not row['source_torque_exact'] or
                pool_exact != pool_total or not row['active_exact'] or
                not row['cache_allocation_exact'] or not row['cache_permutation_exact'] or
                not row['left_exact'] or not row['right_exact'] or
                row['gas_exact'] != 4 or row['ring_exact'] != row['ring_fields']):
            raise ValueError(f'Independent source engine diverged at {step}: {row}')
        rows.append(row)
    continuation = []
    for step in range(5, total_steps + 1):
        state, row = advance(scene, state,
                             straight_hub_motion(scene, step, scene.force.dt),
                             scene.force.dt)
        continuation.append(row)
    return dict(capture=str(folder), native_compared_steps=rows,
                source_only_continuation=continuation,
                total_steps=total_steps,
                per_step_capture_reads_in_engine=False,
                native_phase_outputs_used_as_engine_input=False,
                final_ring_position=state.ring.position,
                final_gas_pressure_pa=state.gas.absolute_pressure_pa,
                continuation_policy='Steps beyond four use a prescribed constant-spin '
                                    'straight hub; call-local scratch starts at zero. '
                                    'This four-step oracle does not validate later source steps.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--steps', type=int, default=16)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.capture, total_steps=a.steps)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(native_steps=len(result['native_compared_steps']),
                          source_steps=len(result['source_only_continuation']),
                          final_ring_position=result['final_ring_position']),
                     indent=2))
