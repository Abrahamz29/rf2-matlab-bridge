"""Bounded ordered regular-triangle selection from ModMode ``aac590``.

This reproduces the native X/Z BVH traversal and the ordinary triangle
branch. Grid-height primitives (flag 0x08) are reported as visits only:
their 7x7 sampling, ``rcpss`` arithmetic and write/tie rules are separate.
All input arrays must come from one terrain-owner snapshot.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct


NODE_SIZE = 32
PRIMITIVE_SIZE = 24
VERTEX_SIZE = 64


@dataclass(frozen=True)
class QueryBounds:
    min_x: float
    min_z: float
    max_x: float
    max_z: float

    def __post_init__(self) -> None:
        values = (self.min_x, self.min_z, self.max_x, self.max_z)
        if (not all(math.isfinite(x) for x in values) or
                self.min_x > self.max_x or self.min_z > self.max_z):
            raise ValueError("Finite ordered X/Z query bounds required")
        try:
            if any(struct.unpack("<f", struct.pack("<f", x))[0] != x
                   for x in values):
                raise ValueError("Query bounds must already be binary32 values")
        except OverflowError as exc:
            raise ValueError("Query bounds outside binary32 range") from exc


@dataclass(frozen=True)
class TerrainSelection:
    regular_primitive_indices: tuple[int, ...]
    grid_primitive_visits: tuple[int, ...]
    visited_nodes: tuple[int, ...]


def _axis_overlaps_triangle(a: float, b: float, c: float,
                            minimum: float, maximum: float) -> bool:
    """Mirror the three-vertex branches at 140aac7c9..140aac884."""
    if a < minimum:
        if minimum <= b:
            return True
        return not (minimum > c)
    if a <= maximum:
        return True
    if maximum >= b:
        return True
    return not (maximum < c)


def select_regular_triangles(nodes: bytes, primitives: bytes, vertices: bytes,
                             query: QueryBounds, *, max_visits: int | None = None
                             ) -> TerrainSelection:
    """Reproduce bounded BVH order and the ordinary ``aac590`` output list.

    ``nodes`` starts at ``terrain+0x68`` and the root is record zero. Primitive
    records are the occupied ``terrain+0x80`` array, vertices the occupied
    ``terrain+0x98`` array. A special-grid primitive is only included in
    ``grid_primitive_visits``; it is not an emitted regular triangle.
    """
    if not isinstance(query, QueryBounds):
        raise TypeError("QueryBounds required")
    if (not nodes or len(nodes) % NODE_SIZE or
            len(primitives) % PRIMITIVE_SIZE or
            len(vertices) % VERTEX_SIZE):
        raise ValueError("Aligned nonempty BVH and primitive/vertex arrays required")
    node_count = len(nodes) // NODE_SIZE
    primitive_count = len(primitives) // PRIMITIVE_SIZE
    vertex_count = len(vertices) // VERTEX_SIZE
    if not primitive_count or not vertex_count:
        raise ValueError("Nonempty primitive and vertex arrays required")
    if max_visits is None:
        max_visits = node_count
    if type(max_visits) is not int or not 1 <= max_visits <= node_count:
        raise ValueError("Bounded positive node visit limit required")

    visited: list[int] = []
    seen: set[int] = set()
    regular: list[int] = []
    grid: list[int] = []
    deferred: list[int] = []
    current = 0
    while True:
        if current not in range(node_count) or current in seen:
            raise ValueError("BVH child outside allocation or repeated")
        if len(visited) >= max_visits:
            raise ValueError("BVH visit bound exceeded")
        seen.add(current)
        visited.append(current)
        at = current * NODE_SIZE
        min_x = struct.unpack_from("<f", nodes, at)[0]
        min_z = struct.unpack_from("<f", nodes, at + 8)[0]
        max_x = struct.unpack_from("<f", nodes, at + 12)[0]
        max_z = struct.unpack_from("<f", nodes, at + 20)[0]
        if not all(math.isfinite(x) for x in (min_x, min_z, max_x, max_z)):
            raise ValueError("Nonfinite BVH bounds outside supported path")
        overlaps = not (query.max_x < min_x or query.min_x > max_x or
                        query.max_z < min_z or query.min_z > max_z)
        if overlaps:
            flags = struct.unpack_from("<I", nodes, at + 24)[0]
            leaf_count = flags & 3
            if leaf_count:
                first = struct.unpack_from("<I", nodes, at + 28)[0]
                if first + leaf_count > primitive_count:
                    raise ValueError("Leaf primitive range outside allocation")
                for index in range(first, first + leaf_count):
                    prim = index * PRIMITIVE_SIZE
                    pflags = primitives[prim + 12]
                    if pflags & 8:
                        grid.append(index)
                        continue
                    if pflags & 0x60:
                        continue
                    indices = struct.unpack_from("<3I", primitives, prim)
                    if any(i >= vertex_count for i in indices):
                        raise ValueError("Primitive vertex outside allocation")
                    x = tuple(struct.unpack_from("<d", vertices,
                                                 i * VERTEX_SIZE + 24)[0]
                              for i in indices)
                    z = tuple(struct.unpack_from("<d", vertices,
                                                 i * VERTEX_SIZE + 40)[0]
                              for i in indices)
                    if not all(math.isfinite(v) for v in (*x, *z)):
                        raise ValueError("Nonfinite triangle outside supported path")
                    if (_axis_overlaps_triangle(*x, query.min_x, query.max_x) and
                            _axis_overlaps_triangle(*z, query.min_z, query.max_z)):
                        regular.append(index)
            else:
                relative = struct.unpack_from("<i", nodes, at + 28)[0]
                if relative % NODE_SIZE:
                    raise ValueError("Unaligned relative BVH child")
                immediate = current + 1
                delayed = current + relative // NODE_SIZE
                if immediate not in range(node_count) or delayed not in range(node_count):
                    raise ValueError("Internal BVH child outside allocation")
                deferred.append(delayed)
                current = immediate
                continue
        if not deferred:
            break
        current = deferred.pop()
    return TerrainSelection(tuple(regular), tuple(grid), tuple(visited))
