"""Build the fixed R1 contact BVH from a TGM lookup and declared scene axes."""

from __future__ import annotations

import struct

from .runtime_initial_bvh import build_initial_bvh
from .runtime_initial_segments import initial_segments
from .runtime_triangle_bvh import BvhNode


def initial_contact_tree(node7, bristle_depth: float, angles):
    """Return source BVH topology and slot maps for 504 initial segments.

    `node7` is a source TGM lookup at the declared initial gas/thermal/spin
    condition. `angles` are the fixed 72-section angle pairs. Terrain
    triangles remain independent scene inputs and are not inferred here.
    """
    segments = initial_segments(node7, bristle_depth, angles)
    raw = b''.join(struct.pack('<6d', *row) for row in segments)
    built = build_initial_bvh(raw)
    nodes = tuple(BvhNode(node.low, node.high, node.leaf_count,
                          node.tail_word) for node in built['nodes'])
    return dict(nodes=nodes, source_to_slot=built['source_to_slot'],
                slot_to_source=built['slot_to_source'],
                initial_segment_bytes=raw,
                decision_count=len(built['decisions']))
