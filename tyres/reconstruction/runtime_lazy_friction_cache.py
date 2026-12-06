"""Bounded 989870 lazy terrain-cache admission for channel-free primitives.

Source: retained ModMode 0x140989870.c:406 and 609-661. The caller supplies
the initial allocation/permutation and native pointer identities. The
channel-bearing primitive branch remains an explicit unsupported boundary.
"""
from __future__ import annotations

import struct

from .runtime_contact_geometry import (prepare_contact_geometry,
                                       profile_from_runtime52)


def replay_lazy_cache(runtime_contacts: dict, primitives: dict[int, dict], *,
                      material_base: int, default_rgba: int,
                      permutation: tuple[int, ...], initial_allocation: bytes,
                      prepared_geometry_by_pool=None) -> dict:
    cache = runtime_contacts['friction_cache']
    capacity, count = cache['capacity'], cache['active_count']
    if (type(capacity) is not int or not 1 <= capacity <= 512 or
            type(count) is not int or not 0 <= count <= capacity or
            len(permutation) != capacity or set(permutation) != set(range(capacity)) or
            len(initial_allocation) != capacity * 0x60):
        raise ValueError('Bounded cache allocation and permutation required')
    if material_base < 0x10000 or default_rgba < 0x10000:
        raise ValueError('Explicit native terrain/default pointers required')
    records = bytearray(initial_allocation)
    generation = (records[permutation[0] * 0x60 + 0x10] + 1) & 0xff
    stages = []
    updated_indices = {}
    for contact in runtime_contacts['contacts']:
        material = contact['material_index']
        geometry = prepare_contact_geometry(
            axis_a=runtime_contacts['axis_a'], axis_b=runtime_contacts['axis_b'],
            axis_c=runtime_contacts['axis_c'], ring_center=runtime_contacts['ring_center'],
            normal=contact['normal'], plane_constant=contact['plane_constant'],
            geometry_cell=contact['geometry_cell'],
            profile_float4=profile_from_runtime52(runtime_contacts['runtime52'], material),
            material_thickness_68=contact['material_thickness_68'],
            remaining_thickness_30=contact['remaining_thickness_30'])
        pool = contact['pool_index']
        if prepared_geometry_by_pool is not None:
            prepared_geometry_by_pool[pool] = geometry
        primitive = int(contact['primitive_pointer'], 16)
        stored = contact['cache_index_62']
        if (type(stored) is not int or not 0 <= stored < capacity or
                primitive not in primitives):
            raise ValueError('Contact cache index or primitive identity')
        entered = bool(contact['packed_states']) or geometry.positive_depth_count > 0
        if not entered:
            stages.append(dict(pool_index=pool, entered=False,
                               positive_depth_count=geometry.positive_depth_count,
                               cache_index=stored))
            updated_indices[pool] = stored
            continue
        selected = stored
        created = False
        if struct.unpack_from('<Q', records, selected * 0x60)[0] != primitive:
            selected = next((index for index in permutation[:count]
                             if struct.unpack_from('<Q', records, index * 0x60)[0] == primitive),
                            None)
            if selected is None:
                if count == capacity:
                    raise NotImplementedError('Cache growth at 991300 needs a bounded oracle')
                selected = permutation[count]
                count += 1
                created = True
                descriptor = primitives[primitive]
                flags, material_id = descriptor['flags'], descriptor['material_id']
                if flags & 0x10:
                    raise NotImplementedError('Channel-bearing terrain cache geometry')
                if not 0 <= material_id < 256:
                    raise ValueError('Primitive material id')
                at = selected * 0x60
                struct.pack_into('<Q', records, at, primitive)
                struct.pack_into('<Q', records, at + 8, material_base + material_id * 0xf0)
                for offset in (0x18, 0x20, 0x28):
                    struct.pack_into('<Q', records, at + offset, default_rgba)
        records[selected * 0x60 + 0x10] = generation
        updated_indices[pool] = selected
        stages.append(dict(pool_index=pool, entered=True,
                           positive_depth_count=geometry.positive_depth_count,
                           cache_index=selected, new_entry=created))
    return dict(capacity=capacity, active_count=count,
                permutation=permutation, allocation=bytes(records),
                contact_cache_indices=updated_indices, stages=stages,
                generation=generation)


def finalize_cache(cache: dict) -> dict:
    """Apply 989870's post-force generation sweep to dd2 and dd8.

    Retained 0x140989870.c:1533-1546 compares record ordinal +0x10,
    decrements dd2 for a stale ordinal, and swaps the permutation positions.
    It does not erase the allocated record or a contact's stored +0x62 index.
    """
    count = cache['active_count']
    permutation = list(cache['permutation'])
    records = cache['allocation']
    position = 0
    while position < count:
        if records[position * 0x60 + 0x10] != cache['generation']:
            count -= 1
            permutation[position], permutation[count] = (
                permutation[count], permutation[position])
        else:
            position += 1
    return {**cache, 'active_count': count,
            'permutation': tuple(permutation)}
