"""Compare a capture-free R1 engine run against a separate 16-step oracle."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import struct

from analyze_r1_linked_wear_motion import load
from compare_r1_independent_engine import _bitwise_floats, _masked_pool
from compare_r1_linked_ring_coupling import body
from compare_r1_linked_ring_frame import state as decode_ring
from runtime_r1_engine import from_capture_setup, advance, straight_hub_motion


def compare(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    if manifest['motion']['runtime_steps'] != 16:
        raise ValueError('Pinned sixteen-step native oracle required')
    scene, state = from_capture_setup(folder)
    runtime, thread = manifest['runtime'], manifest['thread']
    rows = []
    for step in range(1, 17):
        _, native_hub = load(folder, step, 'coupling_enter', runtime, thread)
        _, native_entry = load(folder, step, 'force_enter', runtime, thread)
        previous_scratch = state.removal_scratch_state1
        native_entry_scratch = struct.unpack('<i', native_entry['scratch_j1_entry'])[0]
        try:
            state, source = advance(scene, state, body(native_hub['coupled_body']),
                                    scene.force.dt)
        except Exception as exc:
            return dict(capture=str(folder), rows=rows,
                        stopped_at_step=step, source_error=repr(exc))
        _, native_force = load(folder, step, 'force_leave', runtime, thread)
        _, native_gas = load(folder, step, 'gas_leave', runtime, thread)
        _, native_frame = load(folder, step, 'runtime_leave', runtime, thread)
        force_meta = json.loads((folder / 'motion' / f'{step:02d}' /
                                 'force_leave-ranges.json').read_text())
        force_header = native_force['runtime_header']
        gas_header = native_gas['runtime_header']
        pool_exact, pool_total = _masked_pool(
            state.pool, native_force['pool'], state.written_log_indices)
        native_active_raw = native_force.get('active', b'')
        native_active = tuple((struct.unpack_from('<Q', native_active_raw, i * 8)[0] -
                               scene.force.pool_address) // 0x108
                              for i in range(len(native_active_raw) // 8))
        native_ring = decode_ring(native_frame['runtime_header'][0xe10:0xf68])
        ring_fields = {key: _bitwise_floats(value, getattr(native_ring, key))
                       for key, value in asdict(state.ring).items()}
        gas_source = (state.gas.volume_m3, state.gas.amount_mol,
                      state.gas.temperature_k, state.gas.absolute_pressure_pa)
        gas_native = struct.unpack_from('<4d', gas_header, 0x12b0)
        source_hub = straight_hub_motion(scene, step, scene.force.dt)
        native_hub_body = body(native_hub['coupled_body'])
        row = dict(step=step,
                   force_exact=_bitwise_floats(source['force'],
                       struct.unpack_from('<3d', force_header, 0xe20)),
                   torque_exact=_bitwise_floats(source['torque'],
                       struct.unpack_from('<3d', force_header, 0xf38)),
                   pool_exact=pool_exact, pool_total=pool_total,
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
                   native_entry_scratch_j1=native_entry_scratch,
                   source_previous_leave_scratch_j1=previous_scratch,
                   source_initial_scratch_j1=0,
                   native_leave_scratch_j1=force_meta['scratch_j1_leave_value'],
                   source_leave_scratch_j1=state.removal_scratch_state1,
                   removal_reads=force_meta['scratch_reads'],
                   straight_hub_exact=all(_bitwise_floats(
                       getattr(source_hub, field), getattr(native_hub_body, field))
                       for field in ('position', 'velocity', 'orientation',
                                     'angular_velocity')))
        row['all_physical_exact'] = (row['force_exact'] and row['torque_exact'] and
            row['pool_exact'] == row['pool_total'] and row['active_exact'] and
            row['cache_allocation_exact'] and row['cache_permutation_exact'] and
            row['left_exact'] and row['right_exact'] and row['gas_exact'] == 4 and
            row['ring_exact'] == row['ring_fields'])
        rows.append(row)
    return dict(capture=str(folder), rows=rows,
                scratch_policy='call_local_zero_seed_previous_leave_unused',
                full_physical_exact_steps=sum(r['all_physical_exact'] for r in rows),
                native_steps=16,
                source_engine_reads_capture_during_advance=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(dict(native_steps=result.get('native_steps'),
                          exact_steps=result.get('full_physical_exact_steps'),
                          stopped_at=result.get('stopped_at_step'))))
