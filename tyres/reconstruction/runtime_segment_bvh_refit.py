"""Refit a fixed segment BVH from its current ordered segment endpoints.

This is the bounded AABB boundary after the 504 df8 records have been updated.
It preserves the initial builder's topology and slot order; it does not build
either one or produce the moving segment coordinates.
"""
from __future__ import annotations

import math
import struct

from .runtime_triangle_bvh import BvhNode


def _f32(value: float) -> float:
    try:
        result = struct.unpack('<f', struct.pack('<f', value))[0]
    except (OverflowError, struct.error) as error:
        raise ValueError('Segment coordinate outside binary32 range') from error
    if not math.isfinite(result):
        raise ValueError('Finite segment coordinate required')
    return result


def refit_segment_bvh(topology, segments):
    """Return 32-byte BVH nodes using supplied initial topology/slot order.

    A leaf covers consecutive segment slots. An internal node's first child
    immediately follows it; its signed tail word is the byte offset to its
    second child. All nodes and segments must be covered exactly once.
    """
    topology, segments = tuple(topology), tuple(segments)
    if not 1 <= len(topology) <= 1007 or not 1 <= len(segments) <= 504:
        raise ValueError('Bounded node/segment allocation required')
    if any(not isinstance(node, BvhNode) and not all(
            hasattr(node, name) for name in ('leaf_count', 'tail_word'))
           for node in topology):
        raise ValueError('BVH topology nodes required')
    for pair in segments:
        if (len(pair) != 2 or any(len(point) != 3 for point in pair) or
                not all(math.isfinite(value) for point in pair for value in point)):
            raise ValueError('Finite segment endpoints required')
    children = {}
    visited, leaves = set(), set()
    stack = [0]
    while stack:
        index = stack.pop()
        if index in visited or not 0 <= index < len(topology):
            raise ValueError('Repeated or out-of-range BVH node')
        visited.add(index)
        node = topology[index]
        count, tail = node.leaf_count, node.tail_word
        if type(count) is not int or type(tail) is not int:
            raise ValueError('Integer BVH topology fields required')
        if count:
            if not 1 <= count <= 3 or not 0 <= tail or tail + count > len(segments):
                raise ValueError('Leaf segment span outside allocation')
            for slot in range(tail, tail + count):
                if slot in leaves:
                    raise ValueError('Repeated segment slot')
                leaves.add(slot)
            continue
        if not 0 <= tail <= 0xffffffff:
            raise ValueError('Invalid second-child byte offset')
        offset = struct.unpack('<i', struct.pack('<I', tail))[0]
        first, second = index + 1, index + offset // 32
        if (offset <= 32 or offset % 32 or second <= first or
                second >= len(topology)):
            raise ValueError('Invalid BVH child offset')
        children[index] = (first, second)
        stack.extend((second, first))
    if len(visited) != len(topology) or len(leaves) != len(segments):
        raise ValueError('BVH does not cover every node and segment')

    output = [None] * len(topology)
    for index in range(len(topology) - 1, -1, -1):
        node = topology[index]
        if node.leaf_count:
            endpoints = [point for pair in segments[node.tail_word:
                                                   node.tail_word + node.leaf_count]
                         for point in pair]
            low = tuple(_f32(min(point[axis] for point in endpoints))
                        for axis in range(3))
            high = tuple(_f32(max(point[axis] for point in endpoints))
                         for axis in range(3))
        else:
            first, second = children[index]
            if output[first] is None or output[second] is None:
                raise ValueError('BVH child order is not pre-order')
            low = tuple(min(output[first].low[axis], output[second].low[axis])
                        for axis in range(3))
            high = tuple(max(output[first].high[axis], output[second].high[axis])
                         for axis in range(3))
        output[index] = BvhNode(low, high, node.leaf_count, node.tail_word)
    return tuple(output)


def node_bytes(nodes):
    return b''.join(struct.pack('<6fII', *node.low, *node.high,
                                node.leaf_count, node.tail_word)
                    for node in nodes)
