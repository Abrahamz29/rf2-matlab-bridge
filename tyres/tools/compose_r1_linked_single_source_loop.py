"""Run four R1 steps with source force, gas, and ring state carried together."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from compare_r1_initial_ring_constants import compare as ring_constants
from compare_r1_source_initial_ring import compare as initial_ring
from compare_r1_linked_next_collision import replay_step as collide
from compare_r1_linked_precontact import replay_step as prepare_step
from compare_r1_linked_ring_coupling import replay_step as finish_step
from replay_r1_linked_force_from_pool import replay_step as force_step
from replay_r1_linked_force_from_pool import _pack_ring
from replay_r1_linked_motion_gas import (initial_state as initial_gas_state,
                                         contact_load_from_force,
                                         replay_step as gas_step)
from replay_r1_linked_motion_sector import replay_step as sector_step
from replay_r1_initial_contact_pool import (build as initial_contact_pool,
                                            build_sides as initial_thermal_sides,
                                            initial_cache)
from tyres.reconstruction.runtime_ring_coupling import CoupledBody
from tyres.reconstruction.runtime_force_feedback import force_feedback
from tyres.reconstruction.runtime_thermal_schedule import thermal_sector_schedule
from tyres.reconstruction.tgm_input import load_tgm


def _pool_mask_compare(source: bytes, native: bytes, written_logs: set[int]):
    if len(source) != 504 * 0x108 or len(native) != len(source):
        raise ValueError('Complete contact pools for masked comparison')
    exact = total = 0
    for i in range(504):
        a = i * 0x108
        for offset in range(0x100 if i not in written_logs else 0x108):
            total += 1
            exact += source[a + offset] == native[a + offset]
    return exact, total


def _written_log_indices(replay: dict) -> set[int]:
    return {row['pool_index'] for row in replay['replay']['contacts']
            if any('log_speed' in bristle['replay'].get('stages', {})
                   for bristle in row['result']['bristles'])}


def compose(folder: Path, *, neutral_initial_pool: bool = False) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    if manifest['motion']['runtime_steps'] != 4:
        raise ValueError('Pinned four-step R1 motion capture required')
    runtime, thread = manifest['runtime'], manifest['thread']
    constants = ring_constants(folder)
    if (constants['exact_scalars'] != constants['total_scalars'] or
            constants['runtime52_exact'] != 52):
        raise ValueError('Initial source ring constants differ')
    spring = constants['source_constants']
    gas_state = initial_gas_state(folder)
    source_pool = source_active = source_cache = source_frame = None
    initial_ring_report = None
    written_logs: set[int] = set()
    source_sides = None
    source_empty_cache = None
    if neutral_initial_pool:
        before = json.loads((folder / 'before.json').read_text())
        model = load_tgm(Path(before['target_tgm']))
        source_pool = initial_contact_pool(model)
        source_sides = initial_thermal_sides(model)
        source_empty_cache = initial_cache()
        source_active = ()
        source_frame, initial_ring_report = initial_ring(folder)
        if initial_ring_report['exact_scalars'] != initial_ring_report['total_scalars']:
            raise ValueError('Source initial ring differs')
    source_runtime_header = None
    side = heat = None
    rows = []
    for step in range(1, 5):
        prepared, lookup, prefix, source_header = prepare_step(
            folder, step, incoming_state=source_frame,
            incoming_header=source_runtime_header, return_header=True)
        if (prefix['exact_scalars'] != prefix['total_scalars'] or
                prefix['source_runtime52_exact'] != 52):
            raise ValueError(f'Source prefix diverged at step {step}')
        collision, collision_pool, active, _, source_header = collide(
            folder, step, pool_bytes=source_pool,
            active_pool_indices=source_active,
            prepared_ring=prepared.state, node7=lookup['node7'],
            rotation_squared=prefix['query'][2],
            incoming_runtime_header=source_header,
            return_header=True)
        _, native_collision = load(folder, step, 'collision_leave', runtime, thread)
        collision_masked = _pool_mask_compare(collision_pool,
                                              native_collision['pool'], written_logs)
        if (collision_masked[0] != collision_masked[1] or
                not collision['active_list_exact']):
            raise ValueError(f'Source collision diverged at step {step}: {collision}')
        if side is None:
            _, initial_gas = load(folder, 1, 'gas_enter', runtime, thread)
            side = (source_sides if source_sides is not None else
                    {'left': initial_gas['left'], 'right': initial_gas['right']})
            if any(side[key] != initial_gas[key] for key in ('left', 'right')):
                raise ValueError('Source virgin thermal side differs')
            _, initial_runtime = load(folder, 1, 'runtime_enter', runtime, thread)
            head = initial_runtime['runtime_header']
            heat = tuple(struct.unpack_from('<d', head, 0x458 + i * 0x60)[0]
                         for i in range(8))
        sector = None
        force_pool = collision_pool
        if step in (2, 4):
            sector = sector_step(
                folder, step, incoming_collision_pool=collision_pool,
                incoming_regions=dict(pool=source_pool, **side),
                incoming_gas_temperature=gas_state.temperature_k,
                incoming_runtime_header=source_runtime_header,
                incoming_collision_header=source_header)
            force_pool = sector['regions']['pool']
            source_header = sector['header']
            side = {key: sector['regions'][key] for key in ('left', 'right')}
            heat = tuple(struct.unpack_from('<d', source_header,
                                           0x458 + i * 0x60)[0] for i in range(8))
            _, native_force_entry = load(folder, step, 'force_enter', runtime, thread)
            sector_masked = _pool_mask_compare(force_pool,
                                               native_force_entry['pool'], written_logs)
            if sector_masked[0] != sector_masked[1]:
                raise ValueError(f'Source sector diverged at step {step}')
        else:
            sectors = tuple(struct.unpack_from('<10H', source_header,
                            0x400 + i * 0x60) for i in range(8))
            schedule = thermal_sector_schedule(struct.unpack_from(
                '<I', source_header, 0x3f8)[0], 1.0 / 2400.0, sectors)
            if schedule['selected_sectors']:
                raise ValueError('Unexpected source thermal sector selection')
            staged = bytearray(source_header)
            struct.pack_into('<I', staged, 0x3f8, schedule['final_phase'])
            source_header = bytes(staged)
        force, replay, source_pool, source_active, source_cache = force_step(
            folder, step, pool_bytes=force_pool,
            active_pool_indices=active, incoming_rigid_state=prepared.state,
            runtime52=lookup['runtime52'],
            incoming_runtime_header=source_header,
            cache_allocation=(source_empty_cache['allocation']
                              if neutral_initial_pool else None)
            if step == 1 else source_cache['allocation'],
            cache_active_count=(source_empty_cache['active_count']
                                if neutral_initial_pool else None)
            if step == 1 else source_cache['active_count'],
            cache_permutation=(source_empty_cache['permutation']
                               if neutral_initial_pool else None)
            if step == 1 else source_cache['permutation'])
        _, native_force_entry = load(folder, step, 'force_enter', runtime, thread)
        force_entry_masked = _pool_mask_compare(force_pool,
                                                native_force_entry['pool'], written_logs)
        written_logs.update(_written_log_indices(replay))
        _, native_force_leave = load(folder, step, 'force_leave', runtime, thread)
        force_output_masked = _pool_mask_compare(source_pool,
                                                 native_force_leave['pool'], written_logs)
        if (force_entry_masked[0] != force_entry_masked[1] or
                force_output_masked[0] != force_output_masked[1] or
                not force['source_active_list_exact'] or
                not force['source_cache_allocation_exact'] or
                not force['source_cache_permutation_exact'] or
                force['source_force_errors'] != (0.0, 0.0, 0.0) or
                force['source_torque_errors'] != (0.0, 0.0, 0.0)):
            raise ValueError(f'Source force/full pool diverged at step {step}')
        force_vector = replay['replay']['force_before_tail']
        torque_vector = replay['torque_comparison']['tail']['torque_after_tail']
        gas_result, gas_report = gas_step(
            folder, step, incoming_state=gas_state,
            incoming_temperature=None if sector is None else sector['gas_temperature_k'],
            rotation_squared=prefix['query'][2],
            carcass_temperature=prefix['query'][1],
            contact_load_n=contact_load_from_force(replay))
        if gas_report['exact_fields'] != 4:
            raise ValueError(f'Source gas state diverged at step {step}')
        gas_state = gas_result.state
        ring = CoupledBody(position=prepared.state.position,
                           velocity=prepared.state.velocity,
                           orientation=prepared.state.orientation,
                           angular_velocity=prepared.state.angular_velocity,
                           force=force_vector, torque=torque_vector)
        coupled, frame, finish = finish_step(
            folder, step, incoming_ring=ring,
            incoming_sector_heat=heat,
            incoming_sector_first_moments=tuple(struct.unpack_from(
                '<3d', source_header, 0x420 + i * 0x60) for i in range(8)),
            incoming_mass=prepared.mass,
            incoming_rigid_state=prepared.state,
            incoming_coefficients=lookup['runtime52'][12:24],
            incoming_stiffness=spring['stiffness'],
            incoming_damping=spring['damping'])
        if any(not x['bitwise_equal'] for phase in ('coupling_fields', 'frame_fields')
               for x in finish[phase].values()):
            raise ValueError(f'Source ring/frame diverged at step {step}')
        heat = coupled.sector_heat
        source_frame = frame.state
        feedback = force_feedback(replay,
                                  orientation=prepared.state.orientation,
                                  initial_force=prepared.force)
        next_header = bytearray(source_header)
        struct.pack_into('<I', next_header, 0xd68, len(source_active))
        struct.pack_into('<H', next_header, 0xdd2, source_cache['active_count'])
        struct.pack_into('<I', next_header, 0xf88, feedback['f88'])
        for key in ('12d8', '12e0', '12e8', '12f0'):
            struct.pack_into('<d', next_header, int(key, 16), feedback[key])
        struct.pack_into('<4d', next_header, 0x12b0,
                         gas_state.volume_m3, gas_state.amount_mol,
                         gas_state.temperature_k, gas_state.absolute_pressure_pa)
        for i, value in enumerate(heat):
            struct.pack_into('<d', next_header, 0x458 + i * 0x60, value)
        _pack_ring(next_header, frame.state)
        struct.pack_into('<d', next_header, 0xe18, prepared.mass)
        struct.pack_into('<3d', next_header, 0xe20, *frame.force)
        struct.pack_into('<3d', next_header, 0xf38, *frame.torque)
        source_runtime_header = bytes(next_header)
        next_native_exact = None
        if step < 4:
            _, next_native = load(folder, step + 1, 'runtime_enter', runtime, thread)
            next_native_exact = sum(a == b for a, b in zip(
                source_runtime_header, next_native['runtime_header']))
        rows.append(dict(step=step,
                         source_ring_from_previous=step > 1,
                         source_contact_from_previous=step > 1,
                         source_gas_from_previous=step > 1,
                         prefix_physical_scalars_exact=prefix['exact_scalars'],
                         prefix_physical_scalars_total=prefix['total_scalars'],
                         collision_pool_exact=collision['pool_exact_bytes'],
                         collision_masked_exact=collision_masked[0],
                         collision_masked_total=collision_masked[1],
                         collision_header_exact=collision['source_header_exact_bytes'],
                         force_entry_pool_exact=force['source_entry_pool_exact_bytes'],
                         force_entry_masked_exact=force_entry_masked[0],
                         force_entry_masked_total=force_entry_masked[1],
                         force_entry_header_exact=force['source_entry_header_exact_bytes'],
                         force_pool_exact=force['source_pool_exact_bytes'],
                         force_output_masked_exact=force_output_masked[0],
                         force_output_masked_total=force_output_masked[1],
                         written_log_slots=len(written_logs),
                         force_active_exact=force['source_active_list_exact'],
                         source_cache_allocation_exact=
                         force['source_cache_allocation_exact'],
                         source_cache_permutation_exact=
                         force['source_cache_permutation_exact'],
                         sector_header_exact=(None if sector is None else
                                              sector['full_pre_force_header_bitwise']),
                         gas_exact=gas_report['exact_fields'],
                         coupling_exact=sum(x['bitwise_equal'] for x in
                                            finish['coupling_fields'].values()),
                         frame_exact=sum(x['bitwise_equal'] for x in
                                         finish['frame_fields'].values()),
                         next_runtime_header_exact=next_native_exact,
                         source_force=force_vector, source_torque=torque_vector))
    return dict(capture=str(folder), rows=rows,
                neutral_initial_pool=neutral_initial_pool,
                source_initial_thermal_sides=source_sides is not None,
                source_initial_ring_exact=(None if initial_ring_report is None else
                                           initial_ring_report['exact_scalars']),
                source_initial_ring_constants_exact=constants['exact_scalars'],
                native_initial_inputs=(
                    ('Fixed terrain triangles/BVH topology, material descriptors, '
                     'initial cache, hub and first runtime control header.'
                     if neutral_initial_pool else
                     'First full contact pool, left/right thermal sides, fixed terrain '
                     'triangles/BVH topology, material descriptors, initial cache, '
                     'hub and first runtime control header.')),
                native_intermittent_inputs=(
                    'Coupling/frame still read the prescribed hub trajectory and '
                    'external acceleration. The source RuntimeHeader carries all '
                    'four physical steps but has unmapped, currently unconsumed '
                    'bytes at 0xd4..0x12a and 0x1300..0x13ff; whole-header byte '
                    'parity is therefore not claimed after the first step.'),
                source_only=False)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--neutral-initial-pool', action='store_true')
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    report = compose(a.capture, neutral_initial_pool=a.neutral_initial_pool)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps(report['rows'], indent=2))
