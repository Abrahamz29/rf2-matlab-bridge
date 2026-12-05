"""Feed source collision/sector pool and ring state into R1 force replay."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from capture_runtime_force_phase import decode_epoch
from compare_r1_linked_wear_force_steps import SSE
from compose_r1_linked_force_pool import pack_force_pool
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_force_phase import compare_force_phase
from tyres.reconstruction.runtime_lazy_friction_cache import replay_lazy_cache
from tyres.reconstruction.tgm_input import load_tgm

LABELS = {'runtime_header': 'runtime', 'pool': 'whole contact pool',
          'active': 'active list', 'cache_indices': 'cache permutation',
          'cache_records': 'bounded cache allocation'}


def _pack_ring(header: bytearray, state) -> None:
    fields = ((0xe50, 'position', 3), (0xe38, 'velocity', 3),
              (0xea0, 'orientation', 9), (0xf20, 'momentum', 3),
              (0xef0, 'angular_velocity', 3),
              (0xe68, 'inverse_mass', 1),
              (0xf50, 'principal_inertia', 3),
              (0xf08, 'inverse_principal_inertia', 3),
              (0xe70, 'inverse_world_inertia', 6))
    for offset, key, count in fields:
        value = getattr(state, key)
        values = (value,) if count == 1 else tuple(value)
        if len(values) != count:
            raise ValueError(f'Complete source ring {key}')
        struct.pack_into('<' + str(count) + 'd', header, offset, *values)
    struct.pack_into('<I', header, 0xee8, state.rotation_counter)


def replay_step(folder: Path, step: int, *, pool_bytes: bytes | None = None,
                active_pool_indices: tuple[int, ...] | None = None,
                incoming_rigid_state=None, runtime52=None,
                incoming_runtime_header: bytes | None = None,
                cache_allocation: bytes | None = None,
                cache_active_count: int | None = None,
                cache_permutation: tuple[int, ...] | None = None,
                sse: Path = SSE):
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    model = load_tgm(Path(before['target_tgm']))
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned R1 source TGM')
    runtime, thread = manifest['runtime'], manifest['thread']
    enter_meta, native_enter = load(folder, step, 'force_enter', runtime, thread)
    _, native_leave = load(folder, step, 'force_leave', runtime, thread)
    first_meta, first = load(folder, 1, 'force_enter', runtime, thread)
    fmeta = json.loads((folder / 'force' / '989870_leave-ranges.json').read_text())
    fraw = (folder / 'force' / '989870_leave.bin').read_bytes()
    if fmeta['sha256'] != hashlib.sha256(fraw).hexdigest():
        raise ValueError('Static material packet hash')
    material_row, = [x for x in fmeta['ranges'] if x['label'] == 'nine materials']
    material = fraw[material_row['offset']:material_row['offset'] +
                    material_row['size']]
    static = [('nine materials', material_row['address'], material)]
    for name in ('terrain_material_0','terrain_material_1','default_rgba'):
        row, = [x for x in first_meta['ranges'] if x['label'] == name]
        label = 'vertex RGBA' if name == 'default_rgba' else \
                'named terrain descriptor extent'
        value = first[name] if name == 'default_rgba' else first[name][:0x5c]
        static.append((label, row['address'], value))
    pool_ptr = struct.unpack_from('<Q', native_enter['runtime_header'], 0x708)[0]
    supplied_pool = pool_bytes is not None
    if pool_bytes is None:
        pool_bytes = native_enter['pool']
    pool_bytes = bytes(pool_bytes)
    if len(pool_bytes) != 504 * 0x108:
        raise ValueError('Full source force-entry pool')
    native_active_raw = native_enter.get('active', b'')
    native_active = tuple((struct.unpack_from('<Q', native_active_raw, i * 8)[0] -
                           pool_ptr) // 0x108
                          for i in range(len(native_active_raw) // 8))
    active = native_active if active_pool_indices is None else tuple(active_pool_indices)
    if len(set(active)) != len(active) or any(type(i) is not int or
            not 0 <= i < 504 for i in active):
        raise ValueError('Source force-entry active list')
    header = bytearray(native_enter['runtime_header'] if incoming_runtime_header is None
                       else incoming_runtime_header)
    if len(header) != 0x1408:
        raise ValueError('Complete source runtime header required')
    struct.pack_into('<I', header, 0xd68, len(active))
    struct.pack_into('<3d', header, 0xe20, 0.0, 0.0, 0.0)
    struct.pack_into('<3d', header, 0xf38, 0.0, 0.0, 0.0)
    if incoming_rigid_state is not None:
        _pack_ring(header, incoming_rigid_state)
    if runtime52 is not None:
        if len(runtime52) != 52:
            raise ValueError('Source 52-float lookup required')
        struct.pack_into('<52f', header, 0x1020, *runtime52)
    if cache_active_count is not None:
        if not 0 <= cache_active_count <= 512:
            raise ValueError('Source cache count')
        struct.pack_into('<H', header, 0xdd2, cache_active_count)
    cache_data = (native_enter['cache_records'] if cache_allocation is None
                  else bytes(cache_allocation))
    if len(cache_data) != len(native_enter['cache_records']):
        raise ValueError('Source cache allocation capacity')
    capacity = len(cache_data) // 0x60
    permutation = (struct.unpack('<' + str(capacity) + 'H',
                   native_enter['cache_indices']) if cache_permutation is None
                   else tuple(cache_permutation))
    if (len(permutation) != capacity or set(permutation) != set(range(capacity))):
        raise ValueError('Source cache permutation must cover its allocation')
    permutation_raw = struct.pack('<' + str(capacity) + 'H', *permutation)
    active_raw = struct.pack('<' + str(len(active)) + 'Q',
                             *(pool_ptr + i * 0x108 for i in active))

    def decode(edge: str, dynamic: dict, *, prior=()):
        rows = []
        meta = enter_meta if edge == 'enter' else load(
            folder, step, 'force_leave', runtime, thread)[0]
        for row in meta['ranges']:
            name = row['label']
            if name in LABELS:
                value = dynamic.get(name, b'')
                if value:
                    rows.append((LABELS[name], row['address'], value))
        rows.extend(static)
        raw = bytearray()
        mapped = []
        for label, address, value in rows:
            mapped.append(dict(label=label, address=address,
                               offset=len(raw), size=len(value)))
            raw.extend(value)
        m = dict(runtime=runtime, phase='989870_' + edge,
                 invocation=step, total_bytes=len(raw), ranges=mapped)
        return decode_epoch(m, bytes(raw), extra_pool_indices=prior)

    dynamic = dict(native_enter, runtime_header=bytes(header), pool=pool_bytes,
                   active=active_raw, cache_records=cache_data,
                   cache_indices=permutation_raw)
    enter = decode('enter', dynamic)
    terrain_meta = json.loads((folder / 'terrain' /
        'terrain_input-ranges.json').read_text())
    terrain_raw = (folder / 'terrain' / 'terrain_input.bin').read_bytes()
    primitive_row, = [x for x in terrain_meta['ranges']
                      if x['label'] == 'terrain primitives']
    primitives_raw = terrain_raw[primitive_row['offset']:
                                 primitive_row['offset'] + primitive_row['size']]
    primitives = {int(terrain_meta['primitiveBase'], 16) + i * 24:
                  dict(flags=primitives_raw[i * 24 + 12],
                       material_id=primitives_raw[i * 24 + 19])
                  for i in range(terrain_meta['primitives'])}
    material_base = int(next(x for x in first_meta['ranges'] if
                             x['label'] == 'terrain_material_0')['address'], 16)
    rgba = int(next(x for x in first_meta['ranges'] if
                    x['label'] == 'default_rgba')['address'], 16)
    source_cache = replay_lazy_cache(
        enter['runtime_contacts'], primitives, material_base=material_base,
        default_rgba=rgba, permutation=permutation,
        initial_allocation=cache_data)
    internal_header = bytearray(header)
    struct.pack_into('<H', internal_header, 0xdd2, source_cache['active_count'])
    internal_pool = bytearray(pool_bytes)
    for i, index in source_cache['contact_cache_indices'].items():
        struct.pack_into('<H', internal_pool, i * 0x108 + 0x62, index)
    internal_dynamic = dict(dynamic, runtime_header=bytes(internal_header),
                            pool=bytes(internal_pool),
                            cache_records=source_cache['allocation'])
    source_enter = decode('enter', internal_dynamic)
    leave = decode('leave', native_leave,
                   prior=source_enter['active_pool_indices'])
    native_records = {x['pool_index']: x for x in leave['all_pool_records']}
    leave['runtime_contacts']['contacts'] = [native_records[i] for i in
        source_enter['active_pool_indices']]
    replay = compare_force_phase(model, source_enter['runtime_contacts'],
                                 source_enter, leave,
                                 dt=before['realtime_controller']['single_step_dt'],
                                 rsqrtss=load_rsqrtss(sse))
    predicted, next_active = pack_force_pool(
        pool_bytes, replay, source_cache['contact_cache_indices'])
    native_pool = native_leave['pool']
    native_leave_active_raw = native_leave.get('active', b'')
    native_leave_active = tuple((struct.unpack_from(
        '<Q', native_leave_active_raw, i * 8)[0] - pool_ptr) // 0x108
        for i in range(len(native_leave_active_raw) // 8))
    diff = [i for i, (a, b) in enumerate(zip(predicted, native_pool))
            if a != b]
    report = dict(step=step,
        supplied_pool=supplied_pool,
        supplied_active=active_pool_indices is not None,
        supplied_rigid_state=incoming_rigid_state is not None,
        supplied_runtime52=runtime52 is not None,
        supplied_runtime_header=incoming_runtime_header is not None,
        supplied_cache_permutation=cache_permutation is not None,
        source_cache_permutation_exact=permutation_raw == native_enter['cache_indices'],
        source_entry_header_exact_bytes=sum(a == b for a, b in zip(
            header, native_enter['runtime_header'])),
        source_entry_pool_exact_bytes=sum(a == b for a, b in zip(
            pool_bytes, native_enter['pool'])),
        source_entry_active_exact=active == native_active,
        source_cache_allocation_exact=source_cache['allocation'] ==
                                      native_leave['cache_records'],
        source_active_list_exact=next_active == native_leave_active,
        source_force_errors=replay['force_errors'],
        source_torque_errors=replay['torque_comparison']['errors'],
        source_pool_exact_bytes=len(predicted) - len(diff),
        source_pool_bytes=len(predicted),
        first_pool_byte_difference=diff[0] if diff else None,
        source_active_count=len(next_active))
    return report, replay, predicted, next_active, source_cache


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    manifest = json.loads((a.capture / 'manifest.json').read_text())
    reports = [replay_step(a.capture, step)[0] for step in range(
        1, manifest['motion']['runtime_steps'] + 1)]
    a.out.write_text(json.dumps(reports, indent=2, allow_nan=False))
    print(json.dumps(reports, indent=2))
