"""Build the R1 virgin 504-contact pool from TGM and constructor rules."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from compare_r1_linked_next_collision import replay_step as collide
from compare_r1_linked_precontact import replay_step as prepare_step
from replay_r1_linked_force_from_pool import replay_step as force_step
from tyres.reconstruction.runtime_initial_thermal_grid import initial_thermal_grid
from tyres.reconstruction.runtime_source_thermal import source_thermal_materials
from tyres.reconstruction.tgm_input import load_tgm

COUNT = 72 * 7
STRIDE = 0x108
SENTINEL = bytes.fromhex('13a8d19eddf9e5ff')
NEG_FLT_MAX = bytes.fromhex('000000e0ffffefc7')
TIMER = 0.005333333333333333


def initial_cache(*, capacity: int = 4) -> dict:
    """Choose a bounded empty cache; capacity is an implementation setting."""
    if type(capacity) is not int or capacity <= 0 or capacity > 512:
        raise ValueError('Bounded positive cache capacity required')
    return {'allocation': bytes(capacity * 0x60),
            'permutation': tuple(range(capacity)), 'active_count': 0}


def build(model, *, temperature_k: float = 298.15,
          opaque_log_slots: bytes | None = None) -> bytes:
    """Set modeled bytes; default uninitialized 0x100 slots to zero.

    A caller may provide the 504 captured opaque slots solely for a complete
    native byte-oracle check. They are never used to calculate physics.
    """
    if opaque_log_slots is not None and len(opaque_log_slots) != COUNT * 8:
        raise ValueError('Exactly 504 opaque eight-byte log slots required')
    grid = initial_thermal_grid(source_thermal_materials(model), temperature_k)
    pool = bytearray(COUNT * STRIDE)
    for cell in range(72):
        for material in range(1, 8):
            i = cell * 7 + material - 1
            row = grid[cell * 9 + material]
            at = i * STRIDE
            thermal = (*row['temperatures'], TIMER, row['thickness_30'],
                       row['reciprocal_38'], *row['coefficients_40_58'])
            struct.pack_into('<12d', pool, at, *thermal)
            struct.pack_into('<hhHH', pool, at + 0x60,
                             -1, 0, cell, material - 1)
            pool[at + 0x68:at + 0xb8] = SENTINEL * 10
            pool[at + 0xc0:at + 0xc8] = NEG_FLT_MAX
            struct.pack_into('<d', pool, at + 0xd0, 1.0)
            pool[at + 0xe0:at + 0xe8] = NEG_FLT_MAX
            struct.pack_into('<d', pool, at + 0xf8, 1.0)
            if opaque_log_slots is not None:
                pool[at + 0x100:at + 0x108] = opaque_log_slots[i * 8:i * 8 + 8]
    return bytes(pool)


def build_sides(model, *, temperature_k: float = 298.15) -> dict[str, bytes]:
    grid = initial_thermal_grid(source_thermal_materials(model), temperature_k)
    sides = {'left': bytearray(72 * 0x60), 'right': bytearray(72 * 0x60)}
    for cell in range(72):
        for material, label in ((0, 'left'), (8, 'right')):
            row = grid[cell * 9 + material]
            values = (*row['temperatures'], row['remaining_time_28'],
                      row['thickness_30'], row['reciprocal_38'],
                      *row['coefficients_40_58'])
            struct.pack_into('<12d', sides[label], cell * 0x60, *values)
    return {key: bytes(value) for key, value in sides.items()}


def compare(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    model = load_tgm(Path(before['target_tgm'])).require_valid()
    if model.sha256 != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source R1 TGM changed')
    _, native = load(folder, 1, 'collision_enter',
                     manifest['runtime'], manifest['thread'])
    first = native['pool']
    if len(first) != COUNT * STRIDE:
        raise ValueError('Complete first collision-entry pool required')
    source = build(model)
    source_sides = build_sides(model)
    used_diff = [i for i in range(len(first)) if i % STRIDE < 0x100 and
                 source[i] != first[i]]
    opaque_slots = b''.join(first[i * STRIDE + 0x100:(i + 1) * STRIDE]
                            for i in range(COUNT))
    oracle_pool = build(model, opaque_log_slots=opaque_slots)
    _, native_gas = load(folder, 1, 'gas_enter',
                         manifest['runtime'], manifest['thread'])
    _, native_force_entry = load(folder, 1, 'force_enter',
                                 manifest['runtime'], manifest['thread'])
    sides_exact = {key: sum(a == b for a, b in zip(source_sides[key],
                                                   native_gas[key]))
                   for key in ('left', 'right')}
    prepared, lookup, prefix = prepare_step(folder, 1)
    collision, produced, active, _ = collide(
        folder, 1, pool_bytes=source, active_pool_indices=(),
        prepared_ring=prepared.state, node7=lookup['node7'],
        rotation_squared=prefix['query'][2])
    empty_cache = initial_cache()
    force, replay, force_pool, force_active, cache = force_step(
        folder, 1, pool_bytes=produced, active_pool_indices=active,
        incoming_rigid_state=prepared.state, runtime52=lookup['runtime52'],
        cache_allocation=empty_cache['allocation'],
        cache_permutation=empty_cache['permutation'],
        cache_active_count=empty_cache['active_count'])
    return dict(capture=str(folder), source_tgm_sha256=model.sha256,
                used_bytes_exact=COUNT * 0x100 - len(used_diff),
                used_bytes_total=COUNT * 0x100,
                first_used_byte_difference=used_diff[0] if used_diff else None,
                opaque_log_slot_bytes=COUNT * 8,
                captured_log_slot_overlay_full_pool_exact=oracle_pool == first,
                source_initial_sides_exact_bytes=sides_exact,
                source_initial_side_bytes=72 * 0x60,
                source_initial_cache_zero_exact=
                    native_force_entry['cache_records'] == empty_cache['allocation'],
                source_initial_cache_permutation_identity=
                    native_force_entry['cache_indices'] == struct.pack('<4H',
                        *empty_cache['permutation']),
                neutral_log_collision_output_exact_bytes=collision['pool_exact_bytes'],
                neutral_log_force_output_exact_bytes=force['source_pool_exact_bytes'],
                neutral_log_force_errors=force['source_force_errors'],
                neutral_log_torque_errors=force['source_torque_errors'],
                neutral_log_source_active_exact=force['source_active_list_exact'],
                neutral_log_source_cache_exact=force['source_cache_allocation_exact'],
                scope='One R1 constructor and stationary initial 72x7 contact grid. '
                      'The 0x100 log slot is uninitialized heap data; zero is '
                      'the modeled default and captured bytes only establish '
                      'an optional byte-level oracle.' )


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    report = compare(a.capture)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps(report, indent=2))
