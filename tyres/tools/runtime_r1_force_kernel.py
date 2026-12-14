"""Capture-independent R1 force advance from an initialized static scene.

Static scene data may be loaded once from a retained setup packet. `advance`
does not read files or consult any native force-leave packet.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from compose_r1_linked_force_pool import pack_force_pool
from rf2_runtime_contact_snapshot import prepare_runtime_patch_tables, read_runtime_contacts
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_contact_torque_tail import apply_contact_torque_tail
from tyres.reconstruction.runtime_force_phase import prepare_force_material_inputs, replay_force_phase
from tyres.reconstruction.runtime_lazy_friction_cache import (
    replay_lazy_cache, finalize_cache)
from tyres.reconstruction.runtime_r1_scenario import R1FlatTerrain
from tyres.reconstruction.tgm_input import load_tgm

SSE = ROOT / 'tyres/output/reconstruction/native/rf2_rsqrtss.dll'


@dataclass(frozen=True)
class StaticForceScene:
    model: object
    runtime_address: int
    pool_address: int
    active_address: int
    cache_permutation_address: int
    cache_allocation_address: int
    static_ranges: tuple[tuple[str, int, bytes], ...]
    primitives: dict[int, dict]
    material_base: int
    default_rgba_address: int
    dt: float

    @cached_property
    def patch_material_tables(self):
        (base, data), = ((base, data) for label, base, data in self.static_ranges
                         if label == 'nine materials')

        def read(address, size, label):
            start = address - base
            if not 0 <= start <= len(data) - size:
                raise ValueError(f'Static material range outside allocation: {label}')
            return data[start:start + size]

        return prepare_runtime_patch_tables(read, base)

    @cached_property
    def material_inputs(self):
        return prepare_force_material_inputs(self.model)

    @classmethod
    def from_capture_setup(cls, folder: Path, *, terrain: R1FlatTerrain | None = None):
        """One-time static reader setup; never used during `advance`."""
        folder = Path(folder)
        terrain = R1FlatTerrain() if terrain is None else terrain
        manifest = json.loads((folder / 'manifest.json').read_text())
        before = json.loads((folder / 'before.json').read_text())
        model = load_tgm(Path(before['target_tgm'])).require_valid()
        if model.sha256 != manifest['target_tgm_sha256']:
            raise ValueError('Pinned source R1 TGM changed')
        meta = json.loads((folder / 'motion/01/force_enter-ranges.json').read_text())
        ranges = {row['label']: row for row in meta['ranges']}
        force_meta = json.loads((folder / 'force/989870_enter-ranges.json').read_text())
        force_raw = (folder / 'force/989870_enter.bin').read_bytes()
        nine, = [r for r in force_meta['ranges'] if r['label'] == 'nine materials']
        material = force_raw[nine['offset']:nine['offset'] + nine['size']]
        force_enter = (folder / 'motion/01/force_enter.bin').read_bytes()
        static = [('nine materials', int(nine['address'], 16), material)]
        for key in ('terrain_material_0', 'terrain_material_1', 'default_rgba'):
            row = ranges[key]
            value = force_enter[row['offset']:row['offset'] + row['size']]
            label = 'vertex RGBA' if key == 'default_rgba' else \
                    'named terrain descriptor extent'
            static.append((label, int(row['address'], 16),
                           value if key == 'default_rgba' else value[:0x5c]))
        terrain_meta = json.loads((folder / 'terrain/terrain_input-ranges.json').read_text())
        if terrain_meta['primitives'] != len(terrain.triangles):
            raise ValueError('Declared terrain primitive count differs from setup')
        primitives = {int(terrain_meta['primitiveBase'], 16) + i * 24:
                      dict(flags=terrain.flags[i], material_id=terrain.material_ids[i])
                      for i in range(len(terrain.triangles))}
        return cls(model, int(manifest['runtime'], 16),
                   int(ranges['pool']['address'], 16),
                   int(ranges['active']['address'], 16),
                   int(ranges['cache_indices']['address'], 16),
                   int(ranges['cache_records']['address'], 16),
                   tuple(static), primitives,
                   int(ranges['terrain_material_0']['address'], 16),
                   int(ranges['default_rgba']['address'], 16),
                   before['realtime_controller']['single_step_dt'])


def _decode_contacts(scene: StaticForceScene, header, pool,
                     active: tuple[int, ...], permutation: tuple[int, ...],
                     cache_allocation: bytes, *, cache_only=False):
    if len(header) != 0x1408 or len(pool) != 504 * 0x108:
        raise ValueError('Full source runtime header and pool required')
    if any(type(index) is not int or not 0 <= index < 504 for index in active):
        raise ValueError('Active contact index outside source pool')
    pointers = struct.pack(f'<{len(active)}Q',
                           *(scene.pool_address + i * 0x108 for i in active))
    packed_permutation = struct.pack(f'<{len(permutation)}H', *permutation)
    blocks = ((scene.runtime_address, header), (scene.pool_address, pool),
              (scene.active_address, pointers), (scene.cache_permutation_address, packed_permutation),
              (scene.cache_allocation_address, cache_allocation),
              *((base, data) for _, base, data in scene.static_ranges))
    ranges = tuple((start, start + len(data), memoryview(data)) for start, data in blocks)

    def read(address, size, label):
        if size > 0:
            for start, stop, data in ranges:
                if start <= address and address + size <= stop:
                    offset = address - start
                    return data[offset:offset + size]
        raise ValueError(f'Unmapped source force range {address:#x}+{size}: {label}')

    return read_runtime_contacts(read, scene.runtime_address, include_friction_cache=True,
        include_patch_tables=not cache_only, include_thermal=not cache_only, source_stored_cache=True,
        prepared_patch_tables=None if cache_only else scene.patch_material_tables)


def advance(scene: StaticForceScene, *, header: bytes, pool: bytes,
            active: tuple[int, ...], permutation: tuple[int, ...],
            cache_allocation: bytes, initial_removal_state1=None,
            rsqrtss=None, log_speed_table=None, contact_geometry_transform=None) -> dict:
    """Advance one force phase using current source state only."""
    if len(cache_allocation) != len(permutation) * 0x60:
        raise ValueError('Cache allocation/permutation capacity mismatch')
    enter = _decode_contacts(scene, header, pool, active, permutation, cache_allocation, cache_only=True)
    geometry_by_pool = {}
    cache = replay_lazy_cache(enter, scene.primitives,
                              material_base=scene.material_base,
                              default_rgba=scene.default_rgba_address,
                              permutation=permutation,
                              initial_allocation=cache_allocation,
                              prepared_geometry_by_pool=geometry_by_pool)
    if contact_geometry_transform is not None:
        geometry_by_pool = {index: contact_geometry_transform(geometry)
                            for index, geometry in geometry_by_pool.items()}
    patched_header = bytearray(header)
    struct.pack_into('<H', patched_header, 0xdd2, cache['active_count'])
    patched_pool = bytearray(pool)
    for index, cache_index in cache['contact_cache_indices'].items():
        struct.pack_into('<H', patched_pool, index * 0x108 + 0x62, cache_index)
    # Keep dd2's true active prefix. The source-only decoder resolves a
    # matching stored +0x62 allocation index directly, including stale records
    # outside that prefix, instead of making initialized storage look active.
    prepared = _decode_contacts(scene, patched_header, patched_pool, active, permutation, cache['allocation'])
    source = replay_force_phase(
        scene.model, prepared, prepared, dt=scene.dt,
        initial_force=struct.unpack_from('<3d', patched_header, 0xe20),
        initial_torque=struct.unpack_from('<3d', patched_header, 0xf38),
        initial_removal_state1=initial_removal_state1,
        log_speed_table=log_speed_table,
        prepared_material_inputs=scene.material_inputs,
        prepared_geometry_by_pool=geometry_by_pool,
        rsqrtss=load_rsqrtss(SSE) if rsqrtss is None else rsqrtss)
    scratch = initial_removal_state1
    for row in source['contacts']:
        if row['result']['bristles'][0]['replay']['status'] != \
                'whole_contact_gate_noop':
            scratch = row['result']['states'][1].code
    torque = apply_contact_torque_tail(source, axis_a=prepared['axis_a'],
                                       ring_center=prepared['ring_center'])
    predicted, next_active = pack_force_pool(
        pool, {'replay': source}, cache['contact_cache_indices'])
    cache = finalize_cache(cache)
    return dict(pool=predicted, active=next_active, cache=cache,
                force=source['force_before_tail'],
                torque=torque['torque_after_tail'], replay=source,
                torque_tail=torque, removal_scratch_state1=scratch)
