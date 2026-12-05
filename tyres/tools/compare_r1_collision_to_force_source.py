"""Join source late-BVH candidates to source admission and first force input."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.path[:0] = [str(Path(__file__).resolve().parents[2]),
                str(Path(__file__).resolve().parent)]
from capture_late_triangle import decode_epoch as decode_late
from capture_runtime_force_phase import decode_epoch as decode_force
from tyres.reconstruction.runtime_collision_admission import (
    CollisionCandidate, admit_prepared_candidates)
from tyres.reconstruction.runtime_triangle_bvh import (candidates_from_bvh,
                                                      decode_nodes)


def compare(folder: Path, *, return_pool: bool = False):
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['late']['triangle_count'] < 1:
        raise ValueError('Nonempty complete late triangle list required')
    def packet(sub: Path, stem: str):
        meta = json.loads((sub / f'{stem}-ranges.json').read_text(encoding='utf-8'))
        raw = (sub / f'{stem}.bin').read_bytes()
        if (meta['sha256'] != hashlib.sha256(raw).hexdigest() or
                meta['runtime'] != manifest['runtime'] or
                meta['thread'] != manifest['thread']):
            raise ValueError('Linked packet hash/runtime/thread')
        return meta, raw
    def region(meta: dict, raw: bytes, label: str) -> bytes:
        row, = [r for r in meta['ranges'] if r['label'] == label]
        return raw[row['offset']:row['offset'] + row['size']]
    tree_meta, tree_raw = packet(folder / 'terrain', 'segment_bvh')
    n = tree_meta['node_count']
    nodes = decode_nodes(tree_raw[40:40 + 32 * n], n)
    pool_ids = struct.unpack_from('<504H', tree_raw, 40 + 32 * n + 1008)
    produced = []
    source_counts = []
    for ordinal in range(manifest['late']['triangle_count']):
        meta, raw = packet(folder / 'late' / f'{ordinal:03d}', 'triangle_input')
        inp = decode_late(meta, raw)
        segments_raw = region(meta, raw, 'all updated segments')
        segments = []
        for i in range(504):
            v = struct.unpack_from('<6d', segments_raw, i * 48)
            segments.append((v[:3], v[3:]))
        replay = candidates_from_bvh(inp['vertices'], nodes, segments, pool_ids)
        out_meta, out_raw = packet(folder / 'late' / f'{ordinal:03d}',
                                   'triangle_output')
        native = decode_late(out_meta, out_raw)['candidates']
        candidates = replay['candidates']
        if (len(candidates) != len(native) or any(
                a['pool_index'] != b['pool_index'] or
                any(struct.pack('<d', x) != struct.pack('<d', y)
                    for x, y in zip((a['depth'], *a['point'], *a['normal']),
                                    (b['depth'], *b['point'], *b['normal'])))
                for a, b in zip(candidates, native))):
            raise ValueError('Source/native late candidate stream differs')
        produced.extend(CollisionCandidate(c['pool_index'], c['depth'],
                                           tuple(c['point']), tuple(c['normal']),
                                           int(meta['primitive'], 16))
                        for c in candidates)
        source_counts.append(len(candidates))
    native_metas = []
    for path in sorted((folder / 'thermal').glob('[0-9][0-9][0-9].json')):
        meta = json.loads(path.read_text(encoding='utf-8'))
        if meta['phase'] == 'runtime_collision' and meta['step'] == 1:
            raw = path.with_suffix('.bin').read_bytes()
            if meta['sha256'] != hashlib.sha256(raw).hexdigest():
                raise ValueError('Collision packet hash')
            native_metas.append((meta, raw))
    if [m['edge'] for m, _ in native_metas] != ['enter', 'leave']:
        raise ValueError('First collision entry/leave pair')
    first, last = native_metas
    initial_pool = region(*first, 'pool')
    native_pool = region(*last, 'pool')
    if len(initial_pool) != len(native_pool) or len(initial_pool) != 504 * 0x108:
        raise ValueError('Full collision pool allocation')
    if first[0]['active_contacts'] != 0:
        raise ValueError('Virgin first collision list required')
    ids = list(dict.fromkeys(c.pool_index for c in produced))
    pool = {i: dict(active_index=struct.unpack_from('<h', initial_pool, i * 0x108 + 0x60)[0],
                    depth=struct.unpack_from('<d', initial_pool, i * 0x108 + 0xc0)[0])
            for i in ids}
    admitted = admit_prepared_candidates((), pool, produced)
    prediction = bytearray(initial_pool)
    for index in ids:
        state = admitted['pool'][index]
        base = index * 0x108
        struct.pack_into('<h', prediction, base + 0x60, state['active_index'])
        struct.pack_into('<d', prediction, base + 0xc0, state['depth'])
        if 'normal' in state:
            struct.pack_into('<3d', prediction, base + 0xc8, *state['normal'])
            struct.pack_into('<d', prediction, base + 0xe0, state['plane_constant'])
            struct.pack_into('<Q', prediction, base + 0xe8,
                             state['primitive_pointer'])
    differences = [i for i, (a, b) in enumerate(zip(prediction, native_pool))
                   if a != b]
    force_meta, force_raw = packet(folder / 'force', '989870_enter')
    force = decode_force(force_meta, force_raw)
    native_active = tuple(force['active_pool_indices'])
    result = dict(capture=str(folder),
                source_candidate_counts=source_counts,
                source_candidate_total=len(produced),
                source_admitted_count=len(admitted['active_pool_indices']),
                source_active_pool_indices=admitted['active_pool_indices'],
                source_active_list_matches_force=admitted['active_pool_indices'] == native_active,
                collision_pool_exact_bytes=len(native_pool) - len(differences),
                collision_pool_total_bytes=len(native_pool),
                first_collision_pool_byte_difference=differences[0] if differences else None,
                source_pool_sha256=hashlib.sha256(prediction).hexdigest(),
                native_pool_sha256=hashlib.sha256(native_pool).hexdigest(),
                native_force_entry_pool_matches_collision=(region(force_meta, force_raw,
                                                            'whole contact pool') == native_pool),
                status='exact' if (not differences and
                                   admitted['active_pool_indices'] == native_active) else 'divergent',
                boundary='Source late-BVH candidates and ordered admission from native first-collision '
                         'terrain/BVH/segment/pool seed. Other ring/contact fields start from constructor state.')
    return (result, bytes(prediction)) if return_pool else result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error('Choose a fresh report path')
    result = compare(args.capture)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps({key: result[key] for key in
                      ('status', 'source_candidate_total', 'source_admitted_count',
                       'collision_pool_exact_bytes', 'collision_pool_total_bytes',
                       'first_collision_pool_byte_difference')}, indent=2))
