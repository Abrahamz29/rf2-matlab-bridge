"""Pass source R1 collision pool into force, then its heat into sector/gas."""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[2]),
                str(Path(__file__).resolve().parent)]
from compare_r1_collision_to_force_source import compare as collision_source
from compare_r1_linked_force_cache_source import compare as force_source
from compare_r1_contact_sector_source import compare as sector_source
from compare_r1_contact_gas_source import compare as gas_source


def compose(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    prepared_ring = source_lookup = preparation = collision_composition = None
    collision, source_pool = collision_source(folder, return_pool=True)
    if collision['status'] != 'exact':
        raise ValueError('Collision source pool diverges')
    if 'motion' in manifest:
        from compare_r1_linked_precontact import replay_step as prepare_ring
        from compare_r1_linked_next_collision import replay_step as collide
        prepared_ring, source_lookup, preparation = prepare_ring(folder, 1)
        collision_composition, produced_pool, _, _ = collide(
            folder, 1, prepared_ring=prepared_ring.state,
            node7=source_lookup['node7'], rotation_squared=preparation['query'][2])
        if produced_pool != source_pool:
            raise ValueError('Source prefix/segment/BVH collision differs from admission')
        source_pool = produced_pool
    force, replay, source_entry = force_source(folder,
        source_collision=(collision, source_pool), return_replay=True)
    if (force['force_errors'] != (0.0, 0.0, 0.0) or
            force['torque_errors'] != (0.0, 0.0, 0.0) or
            force['max_abs_contact_field_error'] != 0.0):
        raise ValueError('Source collision-fed force phase diverges')
    def packet(phase: str, edge: str, step: int):
        found = []
        for path in sorted((folder / 'thermal').glob('[0-9][0-9][0-9].json')):
            meta = json.loads(path.read_text(encoding='utf-8'))
            if (meta['phase'], meta['edge'], meta['step']) == (phase, edge, step):
                raw = path.with_suffix('.bin').read_bytes()
                if (meta['sha256'] != hashlib.sha256(raw).hexdigest() or
                        meta['runtime'] != manifest['runtime'] or
                        meta['thread'] != manifest['thread']):
                    raise ValueError('Linked thermal packet hash/owner')
                found.append((meta, raw))
        if len(found) != 1:
            raise ValueError('Unique thermal phase packet required')
        return found[0]
    def region(meta: dict, raw: bytes, label: str) -> bytes:
        row, = [r for r in meta['ranges'] if r['label'] == label]
        return raw[row['offset']:row['offset'] + row['size']]
    collision_enter = packet('runtime_collision', 'enter', 1)
    contact_leave = packet('runtime_contacts', 'leave', 1)
    next_sector = packet('runtime_sector', 'enter', 2)
    gas_enter = packet('runtime_gas', 'enter', 2)
    first_gas_leave = packet('runtime_gas', 'leave', 1)
    first_runtime_leave = packet('runtime', 'leave', 1)
    source_thermal_pool = bytearray(source_pool)
    for row in replay['replay']['contacts']:
        pool = row['pool_index']
        result = row['result']
        state = result['thermal_state']
        values = (*state.temperatures, result['remaining_time_28'],
                  state.thickness_30, state.reciprocal_38,
                  *state.coefficients_40_58)
        if len(values) != 12:
            raise ValueError('Full source thermal cell')
        struct.pack_into('<12d', source_thermal_pool, pool * 0x108, *values)
        struct.pack_into('<d', source_thermal_pool,
                         pool * 0x108 + 0xf8, result['wear_grip'])
    def exact_fields(native: bytes, predicted: bytes, count: int, stride: int) -> int:
        return sum(native[i * stride:i * stride + 8] ==
                   predicted[i * stride:i * stride + 8]
                   for i in range(count))
    native_contact_pool = region(*contact_leave, 'pool')
    next_pool = region(*next_sector, 'pool')
    source_grid = []
    native_grid = []
    contact_grid = []
    side_left = region(*collision_enter, 'left')
    side_right = region(*collision_enter, 'right')
    for cell in range(72):
        for material in range(9):
            if material == 0:
                label, offset, source = 'left', cell * 0x60, side_left
            elif material == 8:
                label, offset, source = 'right', cell * 0x60, side_right
            else:
                label, offset, source = (
                    'pool', (cell * 7 + material - 1) * 0x108, source_thermal_pool)
            source_grid.extend(source[offset:offset + 96][i:i + 8]
                               for i in range(0, 96, 8))
            contact = region(*contact_leave, label)
            nxt = region(*next_sector, label)
            contact_grid.extend(contact[offset:offset + 96][i:i + 8]
                                for i in range(0, 96, 8))
            native_grid.extend(nxt[offset:offset + 96][i:i + 8]
                               for i in range(0, 96, 8))
    contact_exact = sum(a == b for a, b in zip(source_grid, contact_grid))
    next_exact = sum(a == b for a, b in zip(source_grid, native_grid))
    history_exact = sum(source_thermal_pool[i * 0x108 + 0xf0:i * 0x108 + 0xf8] ==
                        next_pool[i * 0x108 + 0xf0:i * 0x108 + 0xf8]
                        for i in range(504))
    weargrip_exact = sum(source_thermal_pool[i * 0x108 + 0xf8:i * 0x108 + 0x100] ==
                         next_pool[i * 0x108 + 0xf8:i * 0x108 + 0x100]
                         for i in range(504))
    if ((contact_exact, next_exact, history_exact, weargrip_exact) !=
            (7776, 7776, 504, 504)):
        raise ValueError('Source force heat does not feed next sector input')
    sector = sector_source(folder / 'thermal', input_regions={
        'pool': bytes(source_thermal_pool), 'left': side_left, 'right': side_right})
    exact_sector = [x for x in sector['candidates'] if
                    x['angular_speed_source'] == 'runtime_entry']
    if (len(exact_sector) != 1 or
            exact_sector[0]['exact_temperatures'] != 450 or
            not exact_sector[0]['gas_temperature_bitwise']):
        raise ValueError('Source-fed sector replay diverges')
    sector_gas = exact_sector[0]['predicted_gas_temperature_k']
    gas_entry_temperature = struct.unpack_from('<d', gas_enter[1], 0x12c0)[0]
    if struct.pack('<d', sector_gas) != struct.pack('<d', gas_entry_temperature):
        raise ValueError('Source sector gas temperature does not reach gas phase')
    gas = gas_source(folder / 'thermal', incoming_gas_temperature_k=sector_gas)
    if gas['exact_fields'] != 4:
        raise ValueError('Source gas phase diverges')
    native_first_gas_force = struct.unpack_from('<3d', first_gas_leave[1], 0xe20)
    native_first_gas_torque = struct.unpack_from('<3d', first_gas_leave[1], 0xf38)
    source_force = replay['replay']['force_before_tail']
    source_torque = replay['torque_comparison']['tail']['torque_after_tail']
    force_to_ring = (all(struct.pack('<d', a) == struct.pack('<d', b)
                         for a, b in zip(source_force, native_first_gas_force)) and
                     all(struct.pack('<d', a) == struct.pack('<d', b)
                         for a, b in zip(source_torque, native_first_gas_torque)))
    ring_composition = None
    if 'motion' in manifest:
        from analyze_r1_linked_wear_motion import load as load_motion
        from compare_r1_linked_ring_coupling import body, replay_step
        if preparation['exact_scalars'] != preparation['total_scalars']:
            raise ValueError('Source pre-collision ring preparation diverges')
        _, coupling_input = load_motion(folder, 1, 'coupling_enter',
                                         manifest['runtime'], manifest['thread'])
        incoming_ring = replace(body(coupling_input['ring_body']),
                                position=prepared_ring.state.position,
                                velocity=prepared_ring.state.velocity,
                                orientation=prepared_ring.state.orientation,
                                angular_velocity=prepared_ring.state.angular_velocity,
                                force=source_force, torque=source_torque)
        _, _, ring_composition = replay_step(folder, 1,
            incoming_ring=incoming_ring, incoming_rigid_state=prepared_ring.state,
            incoming_coefficients=source_lookup['runtime52'][12:24])
        ring_composition['source_precontact'] = preparation
        if not force_to_ring or any(not x['bitwise_equal']
                                    for phase in ('coupling_fields', 'frame_fields')
                                    for x in ring_composition[phase].values()):
            raise ValueError('Source force-fed ring coupling/frame diverges')
    return dict(capture=str(folder), collision=collision,
                source_prefix_segment_bvh_collision=collision_composition,
                force={k: v for k, v in force.items()
                       if k != 'terrain_scenario_constants_from_force_leave'},
                terrain_scenario_constants_from_force_leave=
                    force['terrain_scenario_constants_from_force_leave'],
                first_force_thermal_to_contact_exact=contact_exact,
                first_force_thermal_to_next_sector_exact=next_exact,
                thermal_grid_fields=7776,
                carried_history_exact=history_exact,
                carried_wear_grip_exact=weargrip_exact,
                carried_contact_fields=504,
                sector_exact_temperatures=exact_sector[0]['exact_temperatures'],
                sector_temperature_fields=450,
                source_thermal_regions_passed_to_sector=
                    sector['caller_supplied_thermal_regions'],
                sector_gas_to_gas_entry_bitwise=True,
                source_sector_temperature_passed_to_gas=
                    gas['caller_supplied_gas_temperature'],
                gas_exact_fields=gas['exact_fields'],
                source_force_to_postgas_ring_inputs_bitwise=force_to_ring,
                source_force_coupling_frame=ring_composition,
                ring_state_changed_after_gas=(first_gas_leave[1][0xe50:0xe68] !=
                                              first_runtime_leave[1][0xe50:0xe68]),
                next_boundary=('Source force feeds coupling and ring-frame integration; '
                               'hub state, inertia, prepared springs and coefficients remain '
                               'captured inputs. Next collision/pruning and sector motion '
                               'must consume the generated prior ring state.'
                               if ring_composition is not None else
                               'Ring integration needs same-call coupling/frame inputs; '
                               'second collision needs terrain/candidate and post-prune state.'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh report path')
    result = compose(args.capture)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps({key: result[key] for key in
                      ('first_force_thermal_to_next_sector_exact',
                       'sector_exact_temperatures', 'gas_exact_fields',
                       'source_force_to_postgas_ring_inputs_bitwise')}, indent=2))
