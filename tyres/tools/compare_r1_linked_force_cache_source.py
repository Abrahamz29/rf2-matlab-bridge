"""Replay linked R1 force with source lazy-cache writes and declared terrain.

Run3 captured the terrain descriptor only in the force-leave cache snapshot.
It is a scenario constant supplied to this bounded force replay; the report
does not claim that its value was captured at force entry or derived from TGM.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[2]),
                str(Path(__file__).resolve().parent)]
from capture_runtime_force_phase import decode_epoch
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_force_phase import compare_force_phase
from tyres.reconstruction.runtime_lazy_friction_cache import replay_lazy_cache
from tyres.reconstruction.tgm_input import load_tgm

SSE = Path(__file__).resolve().parents[1] / 'output/reconstruction/native/rf2_rsqrtss.dll'


def compare(folder: Path, sse: Path = SSE, *, source_collision=None,
            return_replay: bool = False):
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    before = json.loads((folder / 'before.json').read_text(encoding='utf-8'))
    model = load_tgm(Path(before['target_tgm']))
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source TGM')
    def region(meta: dict, raw: bytes, label: str) -> bytes:
        row, = [r for r in meta['ranges'] if r['label'] == label]
        return raw[row['offset']:row['offset'] + row['size']]
    epochs = []
    for phase in ('989870_enter', '989870_leave'):
        meta = json.loads((folder / 'force' / f'{phase}-ranges.json').read_text())
        raw = (folder / 'force' / f'{phase}.bin').read_bytes()
        if (meta['sha256'] != hashlib.sha256(raw).hexdigest() or
                meta['thread'] != manifest['thread'] or
                meta['runtime'] != manifest['runtime']):
            raise ValueError('Linked force epoch hash/owner')
        if phase == '989870_enter' and source_collision is not None:
            collision_report, source_pool = source_collision
            if (collision_report['status'] != 'exact' or
                    len(source_pool) != 504 * 0x108):
                raise ValueError('Complete exact source collision state required')
            entry = bytearray(raw)
            pool_row, = [r for r in meta['ranges'] if r['label'] == 'whole contact pool']
            active_row, = [r for r in meta['ranges'] if r['label'] == 'active list']
            pool_ptr = struct.unpack_from('<Q', entry, 0x708)[0]
            active = collision_report['source_active_pool_indices']
            pointers = struct.pack('<' + str(len(active)) + 'Q',
                                   *(pool_ptr + i * 0x108 for i in active))
            if (len(pointers) != active_row['size'] or
                    len(active) != struct.unpack_from('<I', entry, 0xd68)[0]):
                raise ValueError('Source collision active-list size')
            entry[pool_row['offset']:pool_row['offset'] + pool_row['size']] = source_pool
            entry[active_row['offset']:active_row['offset'] + active_row['size']] = pointers
            raw = bytes(entry)
        epochs.append((decode_epoch(meta, raw,
                                    extra_pool_indices=epochs[0][0]['active_pool_indices']
                                    if epochs else ()), meta, raw))
    enter, leave = epochs[0][0], epochs[1][0]
    leave_pool = {c['pool_index']: c for c in leave['all_pool_records']}
    leave['runtime_contacts']['contacts'] = [leave_pool[p] for p in
                                             enter['active_pool_indices']]
    terrain_meta = json.loads((folder / 'terrain' /
                               'terrain_input-ranges.json').read_text())
    terrain_raw = (folder / 'terrain' / 'terrain_input.bin').read_bytes()
    if terrain_meta['sha256'] != hashlib.sha256(terrain_raw).hexdigest():
        raise ValueError('Terrain primitive hash')
    primitive_raw = region(terrain_meta, terrain_raw, 'terrain primitives')
    primitive_base = int(terrain_meta['primitiveBase'], 16)
    primitives = {primitive_base + i * 24:
                  dict(flags=primitive_raw[i * 24 + 12],
                       material_id=primitive_raw[i * 24 + 19])
                  for i in range(terrain_meta['primitives'])}
    height_meta = json.loads((folder / 'terrain' /
                              'terrain_height_inputs-ranges.json').read_text())
    height_raw = (folder / 'terrain' / 'terrain_height_inputs.bin').read_bytes()
    if height_meta['sha256'] != hashlib.sha256(height_raw).hexdigest():
        raise ValueError('Terrain material-base hash')
    cache_enter = enter['runtime_contacts']['friction_cache']
    capacity = cache_enter['capacity']
    permutation_raw = region(epochs[0][1], epochs[0][2], 'cache permutation')
    permutation = struct.unpack('<' + str(capacity) + 'H', permutation_raw)
    source = replay_lazy_cache(enter['runtime_contacts'], primitives,
        material_base=int(height_meta['material_base'], 16),
        default_rgba=int(before['loaded_image_base'], 16) + 0x16468b0,
        permutation=permutation,
        initial_allocation=region(epochs[0][1], epochs[0][2],
                                  'bounded cache allocation'))
    cache_native = region(epochs[1][1], epochs[1][2], 'bounded cache allocation')
    if source['allocation'] != cache_native:
        raise ValueError('Source lazy cache bytes differ from native leave')
    cache_leave = leave['runtime_contacts']['friction_cache']
    if source['active_count'] != cache_leave['active_count']:
        raise ValueError('Source lazy cache active count')
    cache = deepcopy(cache_enter)
    cache['active_count'] = source['active_count']
    cache['active_indices'] = tuple(permutation[:source['active_count']])
    cache['records'] = {}
    terrain_inputs = []
    for index in cache['active_indices']:
        at = index * 0x60
        primitive, terrain = struct.unpack_from('<2Q', source['allocation'], at)
        vertex = tuple(struct.unpack_from('<Q', source['allocation'], at + off)[0]
                       for off in (0x18, 0x20, 0x28))
        origin = struct.unpack_from('<2d', source['allocation'], at + 0x30)
        barycentric = struct.unpack_from('<4d', source['allocation'], at + 0x40)
        native_static = cache_leave['records'][index]
        if (int(native_static['terrain_pointer'], 16) != terrain or
                tuple(int(p, 16) for p in native_static['vertex_pointers']) != vertex):
            raise ValueError('Source pointer identities vs captured terrain constants')
        cache['records'][index] = dict(cache_index=index,
            primitive_pointer=hex(primitive), terrain_pointer=hex(terrain),
            vertex_pointers=tuple(map(hex, vertex)),
            vertex_rgba=native_static['vertex_rgba'], origin_xz=origin,
            barycentric_coefficients=barycentric,
            terrain_fields=native_static['terrain_fields'],
            surface_index_58=native_static['surface_index_58'])
        terrain_inputs.append(dict(cache_index=index, terrain_pointer=hex(terrain),
                                   terrain_fields=native_static['terrain_fields'],
                                   surface_index_58=native_static['surface_index_58'],
                                   default_vertex_rgba=native_static['vertex_rgba']))
    assoc = {row['pool_index']: row for row in cache['contact_associations']}
    for stage in source['stages']:
        if stage['entered']:
            row = assoc[stage['pool_index']]
            row['stored_cache_index'] = stage['cache_index']
            row['resolved_cache_index'] = stage['cache_index']
            row['status'] = 'source_lazy_cache_created_or_matched'
    source_enter = deepcopy(enter)
    source_enter['runtime_contacts']['friction_cache'] = cache
    entry_meta = json.loads((folder / 'thermal' / '017.json').read_text())
    if (entry_meta['phase'], entry_meta['edge'], entry_meta['step']) != ('runtime', 'enter', 1):
        raise ValueError('First runtime step dt boundary')
    dt = struct.unpack('<d', bytes.fromhex(entry_meta['xmm1']))[0]
    replay = compare_force_phase(model, source_enter['runtime_contacts'],
                                 source_enter, leave, dt=dt,
                                 rsqrtss=load_rsqrtss(sse))
    contact_errors = [x for c in replay['contacts'] for key in
                      ('anchor_errors', 'history_velocity_errors',
                       'micro_history_errors', 'temperature_errors',
                       'coupling_errors') for x in c[key]]
    contact_errors += [c[key] for c in replay['contacts'] for key in
                       ('thickness_error', 'reciprocal_error',
                        'remaining_time_error', 'wear_grip_error')]
    result = dict(capture=str(folder), source_sha256=model.sha256, dt=dt,
                source_collision_pool_and_active_list_used=source_collision is not None,
                contacts=len(replay['contacts']),
                cache_allocation_exact_bytes=len(cache_native),
                created_cache_entries=[s['cache_index'] for s in source['stages']
                                       if s.get('new_entry')],
                entered_geometry=sum(s['entered'] for s in source['stages']),
                no_op_geometry=sum(not s['entered'] for s in source['stages']),
                force_errors=replay['force_errors'],
                torque_errors=replay['torque_comparison']['errors'],
                packed_states_exact=sum(c['packed_states_equal'] for c in replay['contacts']),
                active_indices_exact=sum(c['active_index_equal'] for c in replay['contacts']),
                max_abs_contact_field_error=max(map(abs, contact_errors), default=0.0),
                active_list_equal=replay['active_list_equal'],
                terrain_scenario_constants_from_force_leave=terrain_inputs,
                boundary='Cache allocation/associations source-generated from force entry and terrain primitive '
                         'identities. Terrain material values and default RGBA are taken from force leave '
                         'because Run3 did not capture those static scenario fields at force entry.')
    return (result, replay, source_enter) if return_replay else result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--sse', type=Path, default=SSE)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh report path')
    result = compare(args.capture, args.sse)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps({key: result[key] for key in
                      ('contacts', 'force_errors', 'torque_errors',
                       'packed_states_exact', 'max_abs_contact_field_error')}, indent=2))
