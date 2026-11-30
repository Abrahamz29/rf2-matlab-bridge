"""Finite prepared-input translation of ModMode aac390's X/Z triangle metric.

The caller supplies populated terrain arrays; a verified local ``rsqrtss``
callback is used unless one is supplied explicitly.
This does not generate terrain samples or select the triangle candidate list.
"""
from __future__ import annotations

import math
from pathlib import Path
import struct


VERTEX_STRIDE = 0x40
PRIMITIVE_STRIDE = 0x18


def _f32(value: float) -> float:
    try:
        return struct.unpack("<f", struct.pack("<f", value))[0]
    except OverflowError as exc:
        raise ValueError("Metric square exceeds finite binary32 range") from exc


def _reciprocal_length(square: float, rsqrtss) -> float:
    operand = _f32(square)
    if not math.isfinite(operand) or operand <= 0:
        raise ValueError("Finite nondegenerate X/Z edge required")
    result = float(rsqrtss(operand))
    if not math.isfinite(result) or result <= 0 or _f32(result) != result:
        raise ValueError("rsqrtss must return a positive finite binary32 value")
    return result


def _resolve_rsqrtss(rsqrtss):
    if rsqrtss is not None:
        return rsqrtss
    from tyres.tools.runtime_terrain_rsqrtss import load_rsqrtss
    path = Path(__file__).resolve().parents[1] / "output/reconstruction/native/rf2_rsqrtss.dll"
    return load_rsqrtss(path)


def triangle_metric(vertices: bytes, primitive: bytes, point, *, rsqrtss=None) -> float:
    """Return the maximum signed X/Z edge distance in native arithmetic order.

    ``primitive`` is one 24-byte record with three uint32 vertex indices.
    ``vertices`` is the complete populated 64-byte-stride vertex array.
    The point's Y coordinate is ignored by the native metric.
    """
    if len(vertices) == 0 or len(vertices) % VERTEX_STRIDE or len(primitive) != PRIMITIVE_STRIDE:
        raise ValueError("Aligned populated terrain arrays required")
    if len(point) != 3 or not all(math.isfinite(float(v)) for v in point):
        raise ValueError("Finite point3 required")
    ids = struct.unpack_from("<3I", primitive)
    if max(ids) >= len(vertices) // VERTEX_STRIDE:
        raise ValueError("Primitive vertex index outside populated array")
    coords = []
    for index in ids:
        base = index * VERTEX_STRIDE
        x = struct.unpack_from("<d", vertices, base + 0x18)[0]
        z = struct.unpack_from("<d", vertices, base + 0x28)[0]
        if not math.isfinite(x) or not math.isfinite(z):
            raise ValueError("Finite terrain X/Z coordinates required")
        coords.append((x, z))
    (ax, az), (bx, bz), (cx, cz) = coords
    px, pz = float(point[0]), float(point[2])
    rsqrtss = _resolve_rsqrtss(rsqrtss)

    # 140aac406..140aac486: the first signed edge numerator and length.
    ab_x = ax - bx
    ab_z = bz - az
    ab_square = (ab_x * ab_x) + (ab_z * ab_z)
    ab_numerator = (ab_x * (pz - az)) + (ab_z * (px - ax))
    ab = _reciprocal_length(ab_square, rsqrtss) * ab_numerator

    # 140aac48a..140aac4d5: A-C has the opposite X/Z edge orientation.
    ac_x = cx - ax
    ac_z = az - cz
    ac_square = (ac_x * ac_x) + (ac_z * ac_z)
    ac_numerator = (ac_x * (pz - az)) + (ac_z * (px - ax))
    ac = _reciprocal_length(ac_square, rsqrtss) * ac_numerator

    # 140aac4d5..140aac53f: the B-C edge uses the point relative to B.
    bc_x = bx - cx
    bc_z = cz - bz
    bc_square = (bc_x * bc_x) + (bc_z * bc_z)
    bc_numerator = ((pz - bz) * bc_x) + ((px - bx) * bc_z)
    bc = _reciprocal_length(bc_square, rsqrtss) * bc_numerator
    return max(max(ab, ac), bc)


def distance_provider(vertices: bytes, primitives: bytes, primitive_base: int, *, rsqrtss=None):
    """Adapt the pure metric to ``select_primitive``'s pointer identities."""
    if len(primitives) == 0 or len(primitives) % PRIMITIVE_STRIDE:
        raise ValueError("Aligned populated primitive array required")
    if type(primitive_base) is not int or primitive_base <= 0:
        raise ValueError("Positive native primitive-array base required")
    rsqrtss = _resolve_rsqrtss(rsqrtss)

    def distance(identity: int, point) -> float:
        if type(identity) is not int:
            raise ValueError("Integer primitive identity required")
        offset = identity - primitive_base
        if offset < 0 or offset % PRIMITIVE_STRIDE or offset >= len(primitives):
            raise ValueError("Primitive identity outside populated array")
        return triangle_metric(vertices, primitives[offset:offset + PRIMITIVE_STRIDE],
                               point, rsqrtss=rsqrtss)

    return distance
