"""ModMode initial segment BVH candidate from 504 raw segments.

The native aa7fd0 median selector calls MSVC nth-element helpers. Its
partition is reproduced explicitly, with intermediate decisions exposed for
comparison against a same-load native packet.
"""
from dataclasses import dataclass
import math
import struct


def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def _minss(a, b):
    return a if a < b else b  # MINSD/MINSS selects source on equality.


def _maxss(a, b):
    return a if a > b else b  # MAXSD/MAXSS selects source on equality.


@dataclass(frozen=True)
class SegmentRecord:
    source: int
    low: tuple
    high: tuple
    center: tuple


def records_from_bytes(raw):
    if len(raw) != 504 * 48:
        raise ValueError('Expected 504 six-double source segments')
    records = []
    for source in range(504):
        values = struct.unpack_from('<6d', raw, source * 48)
        if not all(map(math.isfinite, values)):
            raise ValueError('Nonfinite source segment')
        a, b = values[:3], values[3:]
        low = tuple(f32(_minss(a[i], b[i])) for i in range(3))
        high = tuple(f32(_maxss(a[i], b[i])) for i in range(3))
        center = tuple(f32(f32(low[i] + high[i]) * 0.5) for i in range(3))
        records.append(SegmentRecord(source, low, high, center))
    return tuple(records)


def _bounds(rows):
    low = list(rows[0].low)
    high = list(rows[0].high)
    for row in rows[1:]:
        for axis in range(3):
            low[axis] = _minss(low[axis], row.low[axis])
            high[axis] = _maxss(high[axis], row.high[axis])
    return tuple(low), tuple(high)


def _volume(rows):
    low, high = _bounds(rows)
    # SUBSS, MULSS in axis Y, X, Z order (aa7b30..aa7b77).
    y = f32(high[1] - low[1])
    x = f32(high[0] - low[0])
    z = f32(high[2] - low[2])
    return f32(f32(y * x) * z)


def _score(rows, split):
    return f32(_volume(rows[:split]) + _volume(rows[split:]))


def _nth_element(rows, nth, axis):
    """MSVC median-guess three-way partition, <=32 insertion-sort remainder."""
    def less(i, j):
        return rows[i].center[axis] < rows[j].center[axis]

    def exchange(i, j):
        rows[i], rows[j] = rows[j], rows[i]

    def med3(first, mid, last):
        if less(mid, first):
            exchange(mid, first)
        if less(last, mid):
            exchange(last, mid)
            if less(mid, first):
                exchange(mid, first)

    def guess_median(first, mid, last):
        count = last-first
        if count > 40:
            step = (count+1)//8
            double = step*2
            med3(first, first+step, first+double)
            med3(mid-step, mid, mid+step)
            med3(last-double, last-step, last)
            med3(first+step, mid, last-step)
        else:
            med3(first, mid, last)

    def partition(first, last):
        pfirst = first+(last-first)//2
        guess_median(first, pfirst, last-1)
        plast = pfirst+1
        while first < pfirst and not less(pfirst-1, pfirst) and not less(pfirst, pfirst-1):
            pfirst -= 1
        while plast < last and not less(plast, pfirst) and not less(pfirst, plast):
            plast += 1
        gfirst, glast = plast, pfirst
        for _ in range(4*(last-first)+10):
            while gfirst < last:
                if less(pfirst, gfirst):
                    gfirst += 1
                elif less(gfirst, pfirst):
                    break
                else:
                    if plast != gfirst:
                        exchange(plast, gfirst)
                    plast += 1
                    gfirst += 1
            while first < glast:
                prev = glast-1
                if less(prev, pfirst):
                    glast -= 1
                elif less(pfirst, prev):
                    break
                else:
                    pfirst -= 1
                    if pfirst != prev:
                        exchange(pfirst, prev)
                    glast -= 1
            if glast == first and gfirst == last:
                return pfirst, plast
            if glast == first:
                if plast != gfirst:
                    exchange(pfirst, plast)
                plast += 1
                exchange(pfirst, gfirst)
                pfirst += 1
                gfirst += 1
            elif gfirst == last:
                glast -= 1
                pfirst -= 1
                if glast != pfirst:
                    exchange(glast, pfirst)
                plast -= 1
                exchange(pfirst, plast)
            else:
                glast -= 1
                exchange(gfirst, glast)
                gfirst += 1
        raise RuntimeError('MSVC median partition failed to converge')

    first, last = 0, len(rows)
    for _ in range(len(rows)+1):
        if last-first <= 32:
            for mid in range(first+1, last):
                value = rows[mid]
                hole = mid
                while hole > first and value.center[axis] < rows[hole-1].center[axis]:
                    rows[hole] = rows[hole-1]
                    hole -= 1
                rows[hole] = value
            return
        lower, upper = partition(first, last)
        if upper <= nth:
            first = upper
        elif lower <= nth:
            return
        else:
            last = lower
    raise RuntimeError('MSVC nth-element failed to converge')


@dataclass(frozen=True)
class BuiltNode:
    low: tuple
    high: tuple
    leaf_count: int
    tail_word: int


def build_initial_bvh(raw):
    """Build a source-only BVH from initial segments and expose split trace."""
    records = records_from_bytes(raw)
    nodes = []
    ordering = []
    decisions = []

    def recurse(rows):
        index = len(nodes)
        nodes.append(None)
        low, high = _bounds(rows)
        if len(rows) <= 3:
            start = len(ordering)
            ordering.extend(row.source for row in rows)
            nodes[index] = BuiltNode(low, high, len(rows), start)
            return
        best = None
        current = list(rows)
        for axis in range(3):
            _nth_element(current, len(current)//2, axis)
            n = len(current)
            for split in (n // 2, (n + 1) // 2) if n % 2 else (n // 2,):
                score = _score(current, split)
                if best is None or score < best[0]:
                    best = (score, axis, split)
        score, axis, split = best
        if axis != 2:
            _nth_element(current, len(current)//2, axis)
        decisions.append(dict(node=index, count=len(rows), axis=axis, split=split, score=score))
        recurse(current[:split])
        second = len(nodes)
        recurse(current[split:])
        nodes[index] = BuiltNode(low, high, 0, (second-index)*32)

    recurse(list(records))
    if len(nodes) > 1007 or len(ordering) != 504 or sorted(ordering) != list(range(504)):
        raise ValueError('Invalid candidate BVH topology')
    source_to_slot = [0]*504
    for slot, source in enumerate(ordering):
        source_to_slot[source] = slot
    return dict(nodes=tuple(nodes), slot_to_source=tuple(ordering),
                source_to_slot=tuple(source_to_slot), decisions=tuple(decisions))


def node_bytes(nodes):
    return b''.join(struct.pack('<6fII', *node.low, *node.high,
                                node.leaf_count, node.tail_word) for node in nodes)


def reordered_bytes(raw, slot_to_source):
    return b''.join(raw[source*48:(source+1)*48] for source in slot_to_source)
