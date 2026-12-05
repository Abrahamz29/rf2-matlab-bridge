"""Compose source moving segments, BVH, candidates, prune and admission."""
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
from capture_late_triangle import decode_epoch as decode_late
from compare_r1_linked_next_segments import compare as segment_source
from compare_r1_initial_segments import _field
from verify_runtime_angle_table import TWO_PI_VA, INV_72_VA, pe_double
from capture_initial_segment_bvh import ANALYSIS_SHA
from tyres.reconstruction.runtime_initial_segments import initial_angle_pairs
from tyres.reconstruction.runtime_segment_producer import produce_segments
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.runtime_collision_admission import (
    CollisionCandidate, admit_prepared_candidates)
from tyres.reconstruction.runtime_collision_prune import prune_collision_contacts
from tyres.reconstruction.runtime_segment_bvh_refit import (
    refit_segment_bvh, node_bytes)
from tyres.reconstruction.runtime_triangle_bvh import (
    candidates_from_bvh, decode_nodes)


def replay_step(folder: Path, step: int, *, pool_bytes: bytes | None = None,
                active_pool_indices: tuple[int, ...] | None = None,
                prepared_ring=None, node7=None,
                rotation_squared: float | None = None,
                incoming_runtime_header: bytes | None = None,
                return_header: bool = False):
    """Return (report, source pool bytes, source active list, source segments).

    The supplied inputs are used directly. Native collision entry/leave are
    read only as oracle; omission chooses that step's native entry. The flat
    terrain triangles and fixed BVH topology/map are declared scenario inputs.
    """
    import math
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    _, native_entry = load(folder, step, 'collision_enter',
                           manifest['runtime'], manifest['thread'])
    _, native_leave = load(folder, step, 'collision_leave',
                           manifest['runtime'], manifest['thread'])
    header = native_entry['runtime_header']
    pool_ptr = struct.unpack_from('<Q', header, 0x708)[0]
    native_active = tuple((struct.unpack_from('<Q', native_entry['active'], i * 8)[0] -
                           pool_ptr) // 0x108
                          for i in range(len(native_entry.get('active', b'')) // 8))
    initial = native_entry['pool'] if pool_bytes is None else bytes(pool_bytes)
    active = native_active if active_pool_indices is None else tuple(active_pool_indices)
    supplied_prepared_ring = prepared_ring is not None
    if (len(initial) != 504 * 0x108 or len(set(active)) != len(active) or
            any(type(i) is not int or not 0 <= i < 504 for i in active)):
        raise ValueError('Complete source collision entry pool/active list')
    if prepared_ring is None or node7 is None or rotation_squared is None:
        from compare_r1_linked_precontact import replay_step as prepare_step
        prefix, lookup, source = prepare_step(folder, step)
        if prepared_ring is None:
            prepared_ring = prefix.state
        if node7 is None:
            node7 = lookup['node7']
        if rotation_squared is None:
            rotation_squared = source['query'][2]
    if hasattr(prepared_ring, 'state'):
        prepared_ring = prepared_ring.state
    tgm = Path(before['target_tgm'])
    if hashlib.sha256(tgm.read_bytes()).hexdigest() != manifest['target_tgm_sha256']:
        raise ValueError('Pinned source TGM')
    model = load_tgm(tgm).require_valid()
    depth = _field(model, 'Realtime', 'BristleLength', 1)[0]
    if struct.pack('<d', depth) != header[0x710:0x718]:
        raise ValueError('Source bristle depth differs from runtime')
    analysis = ROOT / 'tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe'
    pe = analysis.read_bytes()
    if hashlib.sha256(pe).hexdigest() != ANALYSIS_SHA:
        raise ValueError('Unpacked analysis PE changed')
    angles = initial_angle_pairs(pe_double(pe, TWO_PI_VA),
                                 pe_double(pe, INV_72_VA))
    tree_meta = json.loads((folder / 'terrain' /
                            'segment_bvh-ranges.json').read_text())
    tree_raw = (folder / 'terrain' / 'segment_bvh.bin').read_bytes()
    if tree_meta['sha256'] != hashlib.sha256(tree_raw).hexdigest():
        raise ValueError('Same-run fixed BVH topology/map packet')
    nodes = decode_nodes(region(tree_meta, tree_raw,
                                'updated segment BVH nodes'),
                         tree_meta['node_count'])
    source_to_slot = struct.unpack('<504H', region(tree_meta, tree_raw,
                                                  'source to slot map'))
    pool_ids = struct.unpack('<504H', region(tree_meta, tree_raw,
                                             'slot to source map'))
    if not math.isfinite(rotation_squared) or rotation_squared < 0:
        raise ValueError('Finite nonnegative pre-collision rotation squared')
    segments = produce_segments(node7, prepared_ring.position,
                                prepared_ring.orientation, angles, depth,
                                math.sqrt(rotation_squared), source_to_slot)
    segment_raw = b''.join(struct.pack('<6d', *(a + b)) for a, b in segments)
    native_segment = native_leave['segments']
    source_segment_exact = sum(segment_raw[i:i + 8] == native_segment[i:i + 8]
                               for i in range(0, len(segment_raw), 8))
    tree = refit_segment_bvh(nodes, segments)
    produced = []
    counts = []
    for ordinal in range(manifest['late']['triangle_count']):
        sub = folder / 'late' / f'{ordinal:03d}'
        meta = json.loads((sub / 'triangle_input-ranges.json').read_text())
        raw = (sub / 'triangle_input.bin').read_bytes()
        if meta['sha256'] != hashlib.sha256(raw).hexdigest():
            raise ValueError('Static terrain triangle packet hash')
        vertices = decode_late(meta, raw)['vertices']
        primitive = int(meta['primitive'], 16)
        candidates = candidates_from_bvh(vertices, tree, segments, pool_ids)
        counts.append(len(candidates['candidates']))
        produced.extend(CollisionCandidate(
            x['pool_index'], x['depth'], tuple(x['point']),
            tuple(x['normal']), primitive)
            for x in candidates['candidates'])
    depths = {i: struct.unpack_from('<d', initial, i * 0x108 + 0xc0)[0]
              for i in active}
    pruned = prune_collision_contacts(active, depths)
    prediction = bytearray(initial)
    for i, index in pruned['active_indices'].items():
        struct.pack_into('<h', prediction, i * 0x108 + 0x60, index)
    for i, value in pruned['depth_writes'].items():
        struct.pack_into('<d', prediction, i * 0x108 + 0xc0, value)
    candidate_ids = {x.pool_index for x in produced}
    state = {i: dict(active_index=struct.unpack_from('<h', prediction,
                                                     i * 0x108 + 0x60)[0],
                     depth=struct.unpack_from('<d', prediction,
                                              i * 0x108 + 0xc0)[0])
             for i in candidate_ids | set(pruned['active_pool_indices'])}
    admitted = admit_prepared_candidates(pruned['active_pool_indices'],
                                         state, produced)
    for i in candidate_ids:
        row = admitted['pool'][i]
        at = i * 0x108
        struct.pack_into('<h', prediction, at + 0x60, row['active_index'])
        struct.pack_into('<d', prediction, at + 0xc0, row['depth'])
        if 'normal' in row:
            struct.pack_into('<3d', prediction, at + 0xc8, *row['normal'])
            struct.pack_into('<d', prediction, at + 0xe0,
                             row['plane_constant'])
            struct.pack_into('<Q', prediction, at + 0xe8,
                             row['primitive_pointer'])
    post_active = tuple((struct.unpack_from('<Q', native_leave['active'], i * 8)[0] -
                         pool_ptr) // 0x108
                        for i in range(len(native_leave.get('active', b'')) // 8))
    diff = [i for i, (a, b) in enumerate(zip(prediction, native_leave['pool']))
            if a != b]
    report = dict(step=step,
        supplied_pool=pool_bytes is not None,
        supplied_active=active_pool_indices is not None,
        supplied_prepared_ring=supplied_prepared_ring,
        native_entry_pool_exact_bytes=sum(a == b for a, b in zip(
            initial, native_entry['pool'])),
        native_entry_active_equal=active == native_active,
        source_segment_exact=source_segment_exact,
        segment_fields=3024,
        candidate_counts=counts,
        pruned_active=len(pruned['active_pool_indices']),
        source_active=len(admitted['active_pool_indices']),
        native_active=len(post_active),
        active_list_exact=admitted['active_pool_indices'] == post_active,
        pool_exact_bytes=len(prediction) - len(diff),
        pool_total_bytes=len(prediction),
        first_pool_byte_difference=diff[0] if diff else None)
    if not return_header:
        return report, bytes(prediction), admitted['active_pool_indices'], segments
    source_header = bytearray(header if incoming_runtime_header is None
                              else incoming_runtime_header)
    if len(source_header) != 0x1408:
        raise ValueError('Full source collision-entry header required')
    _, first_leave = load(folder, 1, 'collision_leave',
                          manifest['runtime'], manifest['thread'])
    first_header = first_leave['runtime_header']
    first_query_vector = struct.unpack_from('<QQQ', first_header, 0xda0)
    if (first_query_vector[0] == 0 or first_query_vector[1] -
            first_query_vector[0] != 0x10 or
            first_query_vector[2] != first_query_vector[1]):
        raise ValueError('Bounded first query vector allocation')
    if struct.unpack_from('<QQQ', source_header, 0xda0) == (0, 0, 0):
        struct.pack_into('<QQQ', source_header, 0xda0, *first_query_vector)
    vector_begin, _, vector_capacity = struct.unpack_from('<QQQ',
                                                            first_header, 0xdb8)
    if (vector_begin == 0 or vector_capacity < vector_begin or
            (vector_capacity - vector_begin) % 0x40):
        raise ValueError('Bounded first candidate vector allocation')
    last_triangle_count = counts[-1]
    if vector_begin + last_triangle_count * 0x40 > vector_capacity:
        raise ValueError('Source candidate count exceeds first allocation')
    struct.pack_into('<I', source_header, 0xd68,
                     len(admitted['active_pool_indices']))
    struct.pack_into('<QQQ', source_header, 0xdb8,
                     vector_begin, vector_begin + last_triangle_count * 0x40,
                     vector_capacity)
    header_exact = sum(a == b for a, b in zip(source_header,
                                               native_leave['runtime_header']))
    report['source_header_exact_bytes'] = header_exact
    report['source_header_total_bytes'] = len(source_header)
    report['candidate_vector_last_count'] = last_triangle_count
    report['candidate_vector_initial_binding'] = hex(vector_begin)
    report['query_vector_initial_binding'] = hex(first_query_vector[0])
    report['supplied_runtime_header'] = incoming_runtime_header is not None
    return (report, bytes(prediction), admitted['active_pool_indices'],
            segments, bytes(source_header))


def region(meta: dict, raw: bytes, label: str) -> bytes:
    row, = [x for x in meta['ranges'] if x['label'] == label]
    return raw[row['offset']:row['offset'] + row['size']]


def compare(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    segment_report, source_segments = segment_source(folder, return_segments=True)
    if segment_report['source_segment_exact'] != segment_report['segment_fields']:
        raise ValueError('Exact same-run source segments required')
    tree_meta = json.loads((folder / 'terrain' /
                            'segment_bvh-ranges.json').read_text())
    tree_raw = (folder / 'terrain' / 'segment_bvh.bin').read_bytes()
    if tree_meta['sha256'] != hashlib.sha256(tree_raw).hexdigest():
        raise ValueError('Initial tree packet hash')
    nodes = decode_nodes(region(tree_meta, tree_raw,
                                'updated segment BVH nodes'),
                         tree_meta['node_count'])
    pool_ids = struct.unpack('<504H', region(tree_meta, tree_raw,
                                             'slot to source map'))
    triangles = []
    for ordinal in range(manifest['late']['triangle_count']):
        sub = folder / 'late' / f'{ordinal:03d}'
        meta = json.loads((sub / 'triangle_input-ranges.json').read_text())
        raw = (sub / 'triangle_input.bin').read_bytes()
        if (meta['sha256'] != hashlib.sha256(raw).hexdigest() or
                meta['runtime'] != manifest['runtime'] or
                meta['thread'] != manifest['thread']):
            raise ValueError('Same-run terrain triangle')
        triangle = decode_late(meta, raw)
        triangles.append((tuple(tuple(x) for x in triangle['vertices']),
                          int(meta['primitive'], 16)))
    reports = []
    for step in range(1, manifest['motion']['runtime_steps'] + 1):
        native_meta, entry = load(folder, step, 'collision_enter',
                                  manifest['runtime'], manifest['thread'])
        _, leave = load(folder, step, 'collision_leave',
                        manifest['runtime'], manifest['thread'])
        initial = entry['pool']
        native = leave['pool']
        if len(initial) != 504 * 0x108 or len(native) != len(initial):
            raise ValueError('Complete contact pools')
        pool_ptr = struct.unpack_from('<Q', entry['runtime_header'], 0x708)[0]
        active = tuple((struct.unpack_from('<Q', entry['active'], i * 8)[0] -
                        pool_ptr) // 0x108
                       for i in range(len(entry.get('active', b'')) // 8))
        if any(not 0 <= i < 504 for i in active):
            raise ValueError('Collision entry active pointer bounds')
        depths = {i: struct.unpack_from('<d', initial, i * 0x108 + 0xc0)[0]
                  for i in active}
        prune = prune_collision_contacts(active, depths)
        prediction = bytearray(initial)
        for i, index in prune['active_indices'].items():
            struct.pack_into('<h', prediction, i * 0x108 + 0x60, index)
        for i, depth in prune['depth_writes'].items():
            struct.pack_into('<d', prediction, i * 0x108 + 0xc0, depth)
        tree = refit_segment_bvh(nodes, source_segments[step])
        if step == 1 and node_bytes(tree) != region(
                tree_meta, tree_raw, 'updated segment BVH nodes'):
            raise ValueError('First source BVH refit differs from native')
        produced = []
        counts = []
        for vertices, primitive in triangles:
            candidates = candidates_from_bvh(vertices, tree,
                                              source_segments[step], pool_ids)
            counts.append(len(candidates['candidates']))
            produced.extend(CollisionCandidate(
                x['pool_index'], x['depth'], tuple(x['point']),
                tuple(x['normal']), primitive)
                for x in candidates['candidates'])
        candidate_indices = {x.pool_index for x in produced}
        pool = {i: dict(active_index=struct.unpack_from('<h', prediction,
                                                        i * 0x108 + 0x60)[0],
                        depth=struct.unpack_from('<d', prediction,
                                                 i * 0x108 + 0xc0)[0])
                for i in candidate_indices | set(prune['active_pool_indices'])}
        admission = admit_prepared_candidates(prune['active_pool_indices'],
                                              pool, produced)
        for i in candidate_indices:
            row = admission['pool'][i]
            at = i * 0x108
            struct.pack_into('<h', prediction, at + 0x60,
                             row['active_index'])
            struct.pack_into('<d', prediction, at + 0xc0, row['depth'])
            if 'normal' in row:
                struct.pack_into('<3d', prediction, at + 0xc8,
                                 *row['normal'])
                struct.pack_into('<d', prediction, at + 0xe0,
                                 row['plane_constant'])
                struct.pack_into('<Q', prediction, at + 0xe8,
                                 row['primitive_pointer'])
        native_active = tuple((struct.unpack_from('<Q', leave['active'], i * 8)[0] -
                               pool_ptr) // 0x108
                              for i in range(len(leave.get('active', b'')) // 8))
        differences = [i for i, (a, b) in enumerate(zip(prediction, native))
                       if a != b]
        reports.append(dict(step=step,
            entry_active_count=len(active),
            pruned_active_count=len(prune['active_pool_indices']),
            candidate_counts=counts, candidate_total=len(produced),
            source_active_count=len(admission['active_pool_indices']),
            native_active_count=len(native_active),
            active_list_exact=admission['active_pool_indices'] == native_active,
            pool_exact_bytes=len(native) - len(differences),
            pool_total_bytes=len(native),
            first_pool_byte_difference=differences[0] if differences else None,
            source_pool_sha256=hashlib.sha256(prediction).hexdigest(),
            native_pool_sha256=hashlib.sha256(native).hexdigest()))
    return dict(capture=str(folder), reports=reports,
                exact_pool_steps=sum(x['pool_exact_bytes'] == x['pool_total_bytes']
                                     for x in reports),
                exact_active_steps=sum(x['active_list_exact'] for x in reports),
                total_steps=len(reports),
                boundary='Source segments/BVH refit and two flat scene triangles '
                         'are composed with prune/admission from each native '
                         'collision-entry pool/active state; grid branch excluded')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.capture)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False))
    print(json.dumps({key: result[key] for key in (
        'exact_pool_steps', 'exact_active_steps', 'total_steps', 'reports')},
        indent=2))
