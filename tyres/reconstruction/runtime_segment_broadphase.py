"""Finite aaac90 X/Z query against an already updated 32-byte segment BVH.

The caller supplies the six query bounds after native binary32 conversion.
This does not update the tree or reconstruct the grid that made the queries.
"""
import math
import struct

from .runtime_triangle_bvh import BvhNode


def _binary32(value):
    if not math.isfinite(value):
        return False
    try:
        return struct.unpack('<f', struct.pack('<f', value))[0] == value
    except OverflowError:
        return False


def query_segment_bvh(nodes, min_x, min_z, max_x, max_z, *, segment_count=504):
    """Return aaac90 leaf indices in first-child-first depth-first order.

    Bounds and node coordinates are binary32. Touching AABBs overlap. A leaf
    emits its consecutive segment slots; the final word of an internal node
    is the signed byte offset from that node to the deferred second child.
    """
    bounds = (min_x, min_z, max_x, max_z)
    if not all(_binary32(x) for x in bounds) or min_x > max_x or min_z > max_z:
        raise ValueError('Finite ordered binary32 X/Z bounds required')
    if not 1 <= len(nodes) <= 2048 or type(segment_count) is not int or not 1 <= segment_count <= 504:
        raise ValueError('Bounded node and segment allocations required')
    pending = [0]
    seen = set()
    result = []
    trace = []
    while pending:
        index = pending.pop()
        if index in seen or not 0 <= index < len(nodes):
            raise ValueError('Repeated or out-of-range BVH child')
        seen.add(index)
        node = nodes[index]
        if not isinstance(node, BvhNode) or not all(math.isfinite(v) for v in (*node.low, *node.high)):
            raise ValueError('Finite decoded BVH node required')
        if any(a > b for a, b in zip(node.low, node.high)):
            raise ValueError('Ordered BVH node bounds required')
        if max_x < node.low[0] or min_x > node.high[0] or max_z < node.low[2] or min_z > node.high[2]:
            trace.append((index, 'reject'))
            continue
        if type(node.leaf_count) is not int or type(node.tail_word) is not int:
            raise ValueError('Integer BVH node fields required')
        if node.leaf_count:
            if not 1 <= node.leaf_count <= 3 or not 0 <= node.tail_word < segment_count or node.tail_word + node.leaf_count > segment_count:
                raise ValueError('Leaf segment span outside allocation')
            result.extend(range(node.tail_word, node.tail_word + node.leaf_count))
            trace.append((index, 'leaf'))
            continue
        if not 0 <= node.tail_word <= 0xffffffff:
            raise ValueError('Invalid relative child word')
        offset = struct.unpack('<i', struct.pack('<I', node.tail_word))[0]
        if offset == 0 or offset % 32:
            raise ValueError('Invalid relative child offset')
        first, second = index + 1, index + offset // 32
        if first == second or not 0 <= first < len(nodes) or not 0 <= second < len(nodes):
            raise ValueError('BVH child outside allocation')
        pending.extend((second, first))
        trace.append((index, 'internal'))
    return dict(segment_indices=tuple(result), trace=tuple(trace))
