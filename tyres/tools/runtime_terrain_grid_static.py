"""Statically certain pieces of ModMode ``aac590`` special-grid sampling.

This module deliberately does not interpolate heights: that branch uses x86
``rcpss`` approximations and needs a same-call native oracle for parity.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct
from typing import Callable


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


def special_triangle_height(
    vertices: tuple[tuple[float, float, float], ...],
    sample_x: float, sample_z: float, query_y: float,
    coefficients: tuple[int, int, int], material_height: float,
    reciprocal_ss: Callable[[float], float],
) -> float | None:
    """Instruction-ordered ``aacac9..aace8d`` height for ordinary inputs.

    ``vertices`` are (X, Y, Z) in the primitive's uint32 index order.
    ``reciprocal_ss`` must evaluate the machine's float32 ``rcpss`` operation
    on a float32 input and return its float32 result. No Python expression for
    ``1 / value`` is assumed equivalent to that approximate instruction.
    The function returns None when the native X/Z triangle tests reject the
    sample. The caller applies the separate below-query/closest-height rule.
    """
    if len(vertices) != 3 or any(len(vertex) != 3 for vertex in vertices):
        raise ValueError("Three XYZ vertices required")
    if len(coefficients) != 3 or any(not -128 <= n <= 127 for n in coefficients):
        raise ValueError("Three signed int8 sample coefficients required")
    if not all(math.isfinite(value) for vertex in vertices for value in vertex) or not all(
        math.isfinite(value) for value in (sample_x, sample_z, query_y, material_height)
    ):
        raise ValueError("Finite ordinary coordinates and material required")
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = vertices

    dz_c = cz - az
    dy_c = cy - ay
    dy_b = by - ay
    dx_b = bx - ax
    dz_b = bz - az
    dx_c = cx - ax
    plane_x = dy_c * dz_b - dz_c * dy_b
    determinant = dz_c * dx_b - dx_c * dz_b
    plane_z = dx_c * dy_b - dy_c * dx_b
    if determinant <= 0.0:
        return None

    dx_s = sample_x - ax
    dz_s = sample_z - az
    edge = dz_s * (ax - bx)
    edge += dx_s * dz_b
    if edge > 0.0:
        return None
    edge = dz_s * dx_c
    edge += dx_s * (az - cz)
    if edge > 0.0:
        return None
    edge = sample_z * (bx - cx)
    edge += sample_x * (cz - bz)
    upper = bz * (bx - cx)
    upper += bx * (cz - bz)
    if edge > upper:
        return None

    inv_det = 1.0 / determinant
    weight_c = (bx - sample_x) * dz_s
    weight_c -= (bz - sample_z) * dx_s
    weight_c *= inv_det
    weight_b = (cz - sample_z) * dx_s
    weight_b -= (cx - sample_x) * dz_s
    weight_b *= inv_det
    weight_a = 1.0 - weight_c
    weight_a -= weight_b

    plane_num = plane_x * dx_s
    plane_num += determinant * (query_y - ay)
    plane_num += plane_z * dz_s
    plane_distance = plane_num / determinant
    height = query_y - plane_distance

    epsilon = 1.000001
    r_a = _f32(reciprocal_ss(_f32(epsilon - weight_a)))
    r_b = _f32(reciprocal_ss(_f32(epsilon - weight_b)))
    r_c = _f32(reciprocal_ss(_f32(epsilon - weight_c)))
    if not all(math.isfinite(v) for v in (r_a, r_b, r_c)):
        raise ValueError("Finite rcpss results required")
    term_a = weight_a * 2.0
    term_a *= weight_b
    term_a *= r_c
    term_a *= float(coefficients[0]) * (1.0 / 8192.0)
    term_b = weight_b * 2.0
    term_b *= weight_c
    term_b *= r_a
    term_b *= float(coefficients[1]) * (1.0 / 8192.0)
    term_c = weight_c * 2.0
    term_c *= weight_a
    term_c *= r_b
    term_c *= float(coefficients[2]) * (1.0 / 8192.0)
    height += term_a
    height += term_b
    height += term_c
    height -= _f32(material_height)
    return height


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
