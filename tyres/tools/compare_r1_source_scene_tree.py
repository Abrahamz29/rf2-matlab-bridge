"""Check TGM-built initial BVH topology/maps against the runtime fixture."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from runtime_r1_engine import from_capture_setup
from tyres.reconstruction.runtime_r1_source_scene import initial_contact_tree
from tyres.reconstruction.runtime_triangle_bvh import decode_nodes


def checked_spans(metadata: dict, raw: bytes) -> dict[str, bytes]:
    if metadata.get('sha256') != hashlib.sha256(raw).hexdigest() or \
            metadata.get('total_bytes') != len(raw):
        raise ValueError('Native BVH packet digest/size differs')
    result, offset = {}, 0
    for row in metadata['ranges']:
        if (row['label'] in result or row['offset'] != offset or
                row['size'] < 0 or offset + row['size'] > len(raw)):
            raise ValueError('Native BVH ranges are not unique/contiguous/bounded')
        result[row['label']] = raw[offset:offset + row['size']]
        offset += row['size']
    if offset != len(raw):
        raise ValueError('Native BVH ranges do not cover the packet')
    return result


def compare(folder: Path, initial_oracle: Path | None = None) -> dict:
    scene, _ = from_capture_setup(folder)
    lookup = scene.lookup((150000.0, 298.15, 0.0))
    built = initial_contact_tree(lookup['node7'], scene.bristle_depth,
                                 scene.angles)
    native_path = folder / 'terrain/segment_bvh.bin'
    native_meta = json.loads(native_path.with_name(
        'segment_bvh-ranges.json').read_text())
    native_spans = checked_spans(native_meta, native_path.read_bytes())
    native_nodes = decode_nodes(native_spans['updated segment BVH nodes'],
                                native_meta['node_count'])
    native_source_to_slot = struct.unpack('<504H', native_spans['source to slot map'])
    native_slot_to_source = struct.unpack('<504H', native_spans['slot to source map'])
    topology_exact = all((a.leaf_count, a.tail_word) ==
                         (b.leaf_count, b.tail_word)
                         for a, b in zip(built['nodes'], native_nodes))
    report = dict(capture=str(folder), node_count=len(built['nodes']),
                native_node_count=len(native_nodes),
                native_bvh_packet_sha256=native_meta['sha256'],
                comparison_boundary='Native updated-tree topology/maps; '
                    'node bounds change at refit and are not compared here.',
                topology_exact=topology_exact and len(built['nodes']) ==
                               len(native_nodes),
                source_to_slot_exact=built['source_to_slot'] ==
                                     native_source_to_slot,
                slot_to_source_exact=built['slot_to_source'] ==
                                     native_slot_to_source,
                initial_segment_count=len(built['initial_segment_bytes']) // 48,
                decision_count=built['decision_count'])
    if initial_oracle is not None:
        initial_oracle = Path(initial_oracle)
        meta = json.loads((initial_oracle / 'entry-ranges.json').read_text())
        raw = (initial_oracle / 'entry.bin').read_bytes()
        native = checked_spans(meta, raw)['initial_segments']
        if len(native) != len(built['initial_segment_bytes']):
            raise ValueError('Initial segment byte counts differ')
        report['initial_segment_oracle'] = str(initial_oracle)
        report['initial_segment_bytes_exact'] = sum(a == b for a, b in zip(
            built['initial_segment_bytes'], native))
        report['initial_segment_bytes_total'] = len(native)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--initial-oracle', type=Path)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    result = compare(a.capture, a.initial_oracle)
    a.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
