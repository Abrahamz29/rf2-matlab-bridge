"""Pack source bristle, thermal, cache and removal writes into a full R1 pool."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from compare_r1_linked_wear_force_steps import compare as force_replays
from capture_runtime_force_phase import decode_epoch
from tyres.reconstruction.runtime_lazy_friction_cache import replay_lazy_cache


def pack_force_pool(entry_pool: bytes, source_replay: dict,
                    cache_indices: dict[int, int]):
    """Return full source pool and active list after one 989870 invocation."""
    if len(entry_pool) != 504 * 0x108:
        raise ValueError('Complete 504-contact entry pool required')
    active = source_replay['replay']['active_pool_indices']
    written = bytearray(entry_pool)
    for pool, index in source_replay['replay']['active_indices'].items():
        if type(pool) is not int or not 0 <= pool < 504 or \
                type(index) is not int or not -1 <= index < 504:
            raise ValueError('Source active index write')
        struct.pack_into('<h', written, pool * 0x108 + 0x60, index)
    for pool, index in cache_indices.items():
        if type(pool) is not int or not 0 <= pool < 504 or \
                type(index) is not int or not 0 <= index < 512:
            raise ValueError('Source cache index write')
        struct.pack_into('<H', written, pool * 0x108 + 0x62, index)
    for row in source_replay['replay']['contacts']:
        pool = row['pool_index']
        if type(pool) is not int or not 0 <= pool < 504:
            raise ValueError('Source visited pool index')
        at = pool * 0x108
        result = row['result']
        thermal = result['thermal_state']
        values = (*thermal.temperatures, result['remaining_time_28'],
                  thermal.thickness_30, thermal.reciprocal_38,
                  *thermal.coefficients_40_58)
        if len(values) != 12 or len(result['states']) != 2:
            raise ValueError('Complete source contact update')
        struct.pack_into('<12d', written, at, *values)
        struct.pack_into('<d', written, at + 0xf8, result['wear_grip'])
        if not 0 <= result['packed_states'] <= 255:
            raise ValueError('Source packed bristle states')
        written[at + 0x67] = result['packed_states']
        for j, state in enumerate(result['states']):
            struct.pack_into('<3d', written, at + 0x68 + j * 0x18,
                             *state.anchor)
            struct.pack_into('<d', written, at + 0x98 + j * 8,
                             state.history_velocity[0])
            struct.pack_into('<d', written, at + 0xa8 + j * 8,
                             state.history_velocity[1])
            struct.pack_into('<f', written, at + 0xb8 + j * 4,
                             state.micro_history_float32)
        log_values = [bristle['replay']['stages']['log_speed'].coordinate
                      for bristle in result['bristles']
                      if bristle['replay'].get('stages') and
                      'log_speed' in bristle['replay']['stages']]
        if log_values:
            struct.pack_into('<d', written, at + 0x100, log_values[-1])
    if len(set(active)) != len(active) or any(
            type(i) is not int or not 0 <= i < 504 for i in active):
        raise ValueError('Source force active list')
    return bytes(written), tuple(active)


def compare(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    _, replays = force_replays(folder, return_replays=True)
    tmeta = json.loads((folder / 'terrain' /
                        'terrain_input-ranges.json').read_text())
    traw = (folder / 'terrain' / 'terrain_input.bin').read_bytes()
    row, = [x for x in tmeta['ranges'] if x['label'] == 'terrain primitives']
    raw = traw[row['offset']:row['offset'] + row['size']]
    primitives = {int(tmeta['primitiveBase'], 16) + i * 24:
                  dict(flags=raw[i * 24 + 12], material_id=raw[i * 24 + 19])
                  for i in range(tmeta['primitives'])}
    height_meta = json.loads((folder / 'terrain' /
                              'terrain_height_inputs-ranges.json').read_text())
    material_base = int(height_meta['material_base'], 16)
    default_rgba = int(before['loaded_image_base'], 16) + 0x16468b0
    rows = []
    outputs = {}
    for step in range(1, manifest['motion']['runtime_steps'] + 1):
        _, native_entry = load(folder, step, 'force_enter',
                               manifest['runtime'], manifest['thread'])
        _, native_leave = load(folder, step, 'force_leave',
                               manifest['runtime'], manifest['thread'])
        if step == 1:
            initial_meta = json.loads((folder / 'force' /
                '989870_enter-ranges.json').read_text())
            initial_raw = (folder / 'force' / '989870_enter.bin').read_bytes()
            source_enter = decode_epoch(initial_meta, initial_raw)[
                'runtime_contacts']
        else:
            source_enter = replays[step]['source_enter']['runtime_contacts']
        capacity = len(native_entry['cache_indices']) // 2
        permutation = struct.unpack('<' + str(capacity) + 'H',
                                    native_entry['cache_indices'])
        cache = replay_lazy_cache(source_enter, primitives,
            material_base=material_base, default_rgba=default_rgba,
            permutation=permutation,
            initial_allocation=native_entry['cache_records'])
        predicted, active = pack_force_pool(native_entry['pool'],
                                            replays[step]['replay'],
                                            cache['contact_cache_indices'])
        pool_diff = [i for i, (a, b) in enumerate(zip(predicted,
                                                      native_leave['pool']))
                     if a != b]
        pool_ptr = struct.unpack_from('<Q',
            native_entry['runtime_header'], 0x708)[0]
        predicted_active = struct.pack('<' + str(len(active)) + 'Q',
                                       *(pool_ptr + i * 0x108 for i in active))
        row = dict(step=step,
            source_pool_exact_bytes=len(predicted) - len(pool_diff),
            pool_bytes=len(predicted),
            first_pool_byte_difference=pool_diff[0] if pool_diff else None,
            source_active_exact=predicted_active ==
                                native_leave.get('active', b''),
            source_cache_allocation_exact=cache['allocation'] ==
                                          native_leave['cache_records'],
            source_active_count=len(active))
        rows.append(row)
        outputs[step] = (predicted, active)
    report = dict(capture=str(folder), rows=rows,
                  exact_pool_steps=sum(x['source_pool_exact_bytes'] ==
                                       x['pool_bytes'] for x in rows),
                  exact_active_steps=sum(x['source_active_exact'] for x in rows),
                  exact_cache_steps=sum(x['source_cache_allocation_exact']
                                        for x in rows),
                  total_steps=len(rows),
                  boundary='Each source force starts with captured dynamic '
                           'force-entry pool; caller may substitute a source '
                           'pool. Full writes return a source pool/active list.')
    return report, outputs


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    report, _ = compare(a.capture)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False))
    print(json.dumps({key: report[key] for key in (
        'exact_pool_steps', 'exact_active_steps', 'exact_cache_steps',
        'total_steps', 'rows')}, indent=2))
