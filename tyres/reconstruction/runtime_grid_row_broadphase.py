"""Compose six 98f150 grid-row queries with segment BVH and row buckets.

Input grid positions are the *post-height-correction* 7x7 array from this
invocation. BVH nodes are the already updated runtime+de8 tree; df8 segments
are from the same invocation. This module does not produce any of those inputs.

Source: retained 0x14098f150.asm, 9907c0..990a60. The query stores X/Z at
binary32 offsets 0/8 and 12/20; Y extrema occupy offsets 4/16 but aaac90
does not inspect them. We retain Y extrema for packet comparison only.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct
from typing import Sequence

from .runtime_collision_buckets import segment_row_buckets
from .runtime_segment_broadphase import query_segment_bvh
from .runtime_triangle_bvh import BvhNode


@dataclass(frozen=True)
class RowQuery:
    row: int
    low: tuple[float, float, float]
    high: tuple[float, float, float]
    segment_indices: tuple[int, ...]
    buckets: tuple[tuple[int, ...], ...]


def _f32(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("Finite grid coordinate required")
    try:
        result = struct.unpack("<f", struct.pack("<f", value))[0]
    except OverflowError as error:
        raise ValueError("Grid coordinate outside binary32 range") from error
    if not math.isfinite(result):
        raise ValueError("Finite binary32 query coordinate required")
    return result


def query_grid_rows(
    positions_xyz: Sequence[tuple[float, float, float]],
    nodes: Sequence[BvhNode],
    segments: Sequence[tuple[float, float, float, float, float, float]],
    *,
    inverse_spacing: float,
) -> tuple[RowQuery, ...]:
    """Return six bounded binary32 BVH queries and their ordered row buckets.

    The grid has seven points per row. Each query spans two adjacent rows:
    first vertex of the upper row to last vertex of the lower row. Native
    990860..8af scans all fourteen Y values to form its unused Y bounds.
    ``segment_row_buckets`` consumes every ordered broadphase result with the
    upper row's unrounded Z and supplied runtime+728 inverse spacing.
    """
    if len(positions_xyz) != 49 or any(len(p) != 3 for p in positions_xyz):
        raise ValueError("Exactly 49 XYZ grid positions required")
    if not all(math.isfinite(value) for point in positions_xyz for value in point):
        raise ValueError("Finite grid positions required")
    if len(segments) != 504:
        raise ValueError("Exactly 504 prepared df8 segments required")
    if not math.isfinite(inverse_spacing) or inverse_spacing <= 0:
        raise ValueError("Positive finite inverse spacing required")
    rows = []
    for row in range(6):
        first = positions_xyz[7 * row]
        last = positions_xyz[7 * row + 13]
        heights = tuple(_f32(point[1]) for point in positions_xyz[7 * row:7 * row + 14])
        low = (_f32(first[0]), min(heights), _f32(first[2]))
        high = (_f32(last[0]), max(heights), _f32(last[2]))
        traversal = query_segment_bvh(
            nodes, low[0], low[2], high[0], high[2], segment_count=len(segments)
        )
        indices = traversal["segment_indices"]
        buckets = segment_row_buckets(
            segments, indices, row_origin_z=first[2],
            inverse_spacing=inverse_spacing,
        )
        rows.append(RowQuery(row, low, high, indices, buckets))
    return tuple(rows)
