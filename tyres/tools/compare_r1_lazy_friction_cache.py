"""Compare source lazy-cache admission with one linked R1 force phase."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[2]),
                str(Path(__file__).resolve().parent)]
from capture_runtime_force_phase import decode_epoch
from tyres.reconstruction.runtime_lazy_friction_cache import replay_lazy_cache


def compare(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    before = json.loads((folder / 'before.json').read_text(encoding='utf-8'))
    epochs = []
    for phase in ('989870_enter', '989870_leave'):
        meta = json.loads((folder / 'force' / f'{phase}-ranges.json').read_text())
        raw = (folder / 'force' / f'{phase}.bin').read_bytes()
        if (meta['sha256'] != hashlib.sha256(raw).hexdigest() or
                meta['thread'] != manifest['thread'] or
                meta['runtime'] != manifest['runtime']):
            raise ValueError('Linked force epoch hash/owner')
        epochs.append((decode_epoch(meta, raw), meta, raw))
    def region(meta: dict, raw: bytes, label: str) -> bytes:
        row, = [r for r in meta['ranges'] if r['label'] == label]
        return raw[row['offset']:row['offset'] + row['size']]
    terrain_meta = json.loads((folder / 'terrain' /
                               'terrain_input-ranges.json').read_text())
    terrain_raw = (folder / 'terrain' / 'terrain_input.bin').read_bytes()
    if terrain_meta['sha256'] != hashlib.sha256(terrain_raw).hexdigest():
        raise ValueError('Terrain input hash')
    primitive_base = int(terrain_meta['primitiveBase'], 16)
    primitive_raw = region(terrain_meta, terrain_raw, 'terrain primitives')
    primitives = {}
    for i in range(terrain_meta['primitives']):
        row = primitive_raw[i * 24:(i + 1) * 24]
        primitives[primitive_base + i * 24] = dict(flags=row[12], material_id=row[19])
    height_meta = json.loads((folder / 'terrain' /
                              'terrain_height_inputs-ranges.json').read_text())
    height_raw = (folder / 'terrain' / 'terrain_height_inputs.bin').read_bytes()
    if height_meta['sha256'] != hashlib.sha256(height_raw).hexdigest():
        raise ValueError('Terrain material-base hash')
    permutation_raw = region(epochs[0][1], epochs[0][2], 'cache permutation')
    cap = epochs[0][0]['runtime_contacts']['friction_cache']['capacity']
    permutation = struct.unpack('<' + str(cap) + 'H', permutation_raw)
    old = region(epochs[0][1], epochs[0][2], 'bounded cache allocation')
    native = region(epochs[1][1], epochs[1][2], 'bounded cache allocation')
    replay = replay_lazy_cache(epochs[0][0]['runtime_contacts'], primitives,
        material_base=int(height_meta['material_base'], 16),
        default_rgba=int(before['loaded_image_base'], 16) +
                     0x16468b0,
        permutation=permutation, initial_allocation=old)
    leave = {c['pool_index']: c for c in epochs[1][0]['all_pool_records']}
    index_errors = [pool for pool, index in replay['contact_cache_indices'].items()
                    if leave[pool]['cache_index_62'] != index]
    record_differences = [i for i, (a, b) in enumerate(zip(replay['allocation'], native))
                          if a != b]
    native_count = epochs[1][0]['runtime_contacts']['friction_cache']['active_count']
    return dict(capture=str(folder), source_sha256=manifest['target_tgm_sha256'],
                primitive_count=len(primitives),
                geometry_entered=sum(s['entered'] for s in replay['stages']),
                geometry_skipped=sum(not s['entered'] for s in replay['stages']),
                created_cache_entries=[s['cache_index'] for s in replay['stages']
                                       if s.get('new_entry')],
                active_cache_source=replay['active_count'],
                active_cache_native=native_count,
                cache_allocation_exact_bytes=len(native) - len(record_differences),
                cache_allocation_total_bytes=len(native),
                first_cache_byte_difference=record_differences[0] if record_differences else None,
                contact_cache_indices_exact=len(replay['contact_cache_indices']) - len(index_errors),
                contact_cache_indices_total=len(replay['contact_cache_indices']),
                contact_cache_index_mismatches=index_errors,
                status='exact' if (not record_differences and not index_errors and
                                   replay['active_count'] == native_count) else 'divergent',
                boundary='Source admission from native force-entry state and native pointer/primitive identities; '
                         'channel-bearing cache geometry and cache growth are separate branches')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh report path')
    result = compare(args.capture)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps(result, indent=2))
