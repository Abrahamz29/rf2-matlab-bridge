"""Replay the bounded special-grid part of ``aac590`` from prepared inputs.

The caller supplies primitive visit order from the terrain BVH, the 49
pre-call sample coordinates, and an SSE ``rcpss`` callback. This is a source
translation for finite ordinary inputs, pending same-call native comparison.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct
from typing import Callable, Sequence

from tyres.tools.runtime_terrain_grid_static import (
    decode_grid_primitive, should_replace_height, special_triangle_height,
    triangle_grid_rectangle,
)


@dataclass(frozen=True)
class GridReplay:
    positions_xyz: tuple[tuple[float, float, float], ...]
    primitive_indices: tuple[int | None, ...]


def replay_grid_visits(
    visits: Sequence[int], primitives: bytes, vertices: bytes,
    material_heights: bytes, positions_xyz: Sequence[tuple[float, float, float]],
    query_y: float, origin_x: float, origin_z: float, spacing: float,
    reciprocal_ss: Callable[[float], float],
) -> GridReplay:
    """Apply special primitive visits in BVH order to a prepared 7x7 grid.

    Primitive and vertex arrays use native 24- and 64-byte records. Materials
    are binary32 values indexed by primitive byte +19. Initial sample Y and
    pointer bytes are not inputs to this rule: the native initialized flag is
    cleared at function entry, so the first eligible hit owns each sample.
    """
    if len(positions_xyz) != 49 or any(len(p) != 3 for p in positions_xyz):
        raise ValueError("Exactly 49 XYZ sample slots required")
    if len(primitives) % 24 or len(vertices) % 64 or len(material_heights) % 4:
        raise ValueError("Misaligned native terrain arrays")
    if not all(math.isfinite(v) for p in positions_xyz for v in p) or not all(
        math.isfinite(v) for v in (query_y, origin_x, origin_z, spacing)
    ):
        raise ValueError("Finite ordinary inputs required")
    if spacing <= 0:
        raise ValueError("Positive sample spacing required")
    out = [tuple(p) for p in positions_xyz]
    owners: list[int | None] = [None] * 49
    primitive_count = len(primitives) // 24
    vertex_count = len(vertices) // 64
    material_count = len(material_heights) // 4
    for index in visits:
        if type(index) is not int or not 0 <= index < primitive_count:
            raise ValueError("Primitive visit outside allocation")
        vertex_ids, coefficients, material_id = decode_grid_primitive(
            primitives[index * 24:(index + 1) * 24]
        )
        if any(vertex_id >= vertex_count for vertex_id in vertex_ids) or material_id >= material_count:
            raise ValueError("Grid primitive references outside allocation")
        triangle = tuple(
            struct.unpack_from("<3d", vertices, vertex_id * 64 + 24)
            for vertex_id in vertex_ids
        )
        rectangle = triangle_grid_rectangle(
            tuple(v[0] for v in triangle), tuple(v[2] for v in triangle),
            origin_x, origin_z, spacing,
        )
        if rectangle is None:
            continue
        material = struct.unpack_from("<f", material_heights, material_id * 4)[0]
        for slot in rectangle.indices(7):
            x, initial_y, z = positions_xyz[slot]
            candidate = special_triangle_height(
                triangle, x, z, query_y, coefficients, material, reciprocal_ss,
            )
            if candidate is None:
                continue
            previous = out[slot][1] if owners[slot] is not None else None
            if should_replace_height(query_y, candidate, previous):
                out[slot] = (x, candidate, z)
                owners[slot] = index
    return GridReplay(tuple(out), tuple(owners))
