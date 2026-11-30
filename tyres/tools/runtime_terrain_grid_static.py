"""Statically certain pieces of ModMode ``aac590`` special-grid sampling.

This module deliberately does not interpolate heights: that branch uses x86
``rcpss`` approximations and needs a same-call native oracle for parity.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct


GRID_FLAG = 0x08
PRIMITIVE_SIZE = 24
VERTEX_SIZE = 64


def _f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


@dataclass(frozen=True)
class GridRectangle:
    """Inclusive X/Z bounds; linear address is ``size*x + z``."""

    min_x: int
    max_x: int
    min_z: int
    max_z: int

    def indices(self, size: int) -> tuple[int, ...]:
        if size < 1 or not (0 <= self.min_x <= self.max_x < size and
                             0 <= self.min_z <= self.max_z < size):
            raise ValueError("Grid rectangle outside allocation")
        return tuple(size * x + z for x in range(self.min_x, self.max_x + 1)
                     for z in range(self.min_z, self.max_z + 1))


def triangle_grid_rectangle(
    x: tuple[float, float, float], z: tuple[float, float, float],
    origin_x: float, origin_z: float, spacing: float, size: int = 7,
) -> GridRectangle | None:
    """Reproduce the bounding-index stage at ``aac945..aaca98``.

    Triangle bounds undergo binary64 min/max then binary32 conversion. The
    latter is widened back to binary64 before subtraction and multiplication
    by the binary64 reciprocal of spacing. ``cvttsd2si`` truncates to zero.
    Only finite, ordinary in-range inputs are supported here.
    """
    if len(x) != 3 or len(z) != 3 or size < 1 or not math.isfinite(spacing) or spacing <= 0:
        raise ValueError("Three vertices, positive spacing and grid size required")
    if not all(math.isfinite(v) for v in (*x, *z, origin_x, origin_z)):
        raise ValueError("Finite coordinates required")
    try:
        inv = 1.0 / spacing
        xmin, xmax = _f32(min(x)), _f32(max(x))
        zmin, zmax = _f32(min(z)), _f32(max(z))
    except OverflowError as exc:
        raise ValueError("Coordinates outside binary32 range") from exc
    raw_xmin = math.trunc((xmin - origin_x) * inv)
    raw_xmax = math.trunc((xmax - origin_x) * inv)
    raw_zmin = math.trunc((zmin - origin_z) * inv)
    raw_zmax = math.trunc((zmax - origin_z) * inv)
    if any(not -(2**31) <= v < 2**31 for v in
           (raw_xmin, raw_xmax, raw_zmin, raw_zmax)):
        raise ValueError("cvttsd2si outside supported signed int32 range")
    if (raw_xmin > size - 1 or raw_xmax < 0 or
            raw_zmin > size - 1 or raw_zmax < 0):
        return None
    return GridRectangle(max(0, raw_xmin), min(size - 1, raw_xmax),
                         max(0, raw_zmin), min(size - 1, raw_zmax))


def decode_grid_primitive(record: bytes) -> tuple[tuple[int, int, int], tuple[int, int, int], int]:
    """Return vertex indices, signed sample coefficients and material index.

    Layout at ``aac918..aac932`` and ``aacd3c..aace80``: three uint32 vertex
    indices at +0/+4/+8; special-grid flag at +12; three int8 coefficients
    at +13..15; uint8 material index at +19.
    """
    if len(record) != PRIMITIVE_SIZE or not record[12] & GRID_FLAG:
        raise ValueError("24-byte special-grid primitive required")
    return (struct.unpack_from("<3I", record),
            struct.unpack_from("<3b", record, 13), record[19])


def should_replace_height(query_y: float, candidate_y: float,
                          previous_y: float | None) -> bool:
    """Height tie rule at ``aace92..aaced0`` for finite heights.

    Only candidates strictly below the query Y are eligible. If a
    previous height exists, the new downward distance must be strictly less.
    Equal distances leave the earlier primitive in place.
    """
    if not all(math.isfinite(v) for v in (query_y, candidate_y)) or (
            previous_y is not None and not math.isfinite(previous_y)):
        raise ValueError("Finite heights required")
    delta = candidate_y - query_y
    return delta < 0 and (previous_y is None or abs(delta) < abs(previous_y - query_y))
