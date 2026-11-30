"""Compose the bounded ``aac590`` BVH and special-grid prepared-input path.

Every array and query parameter must belong to one terrain-owner call. This
does not construct those inputs or replace a same-call native comparison.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

from tyres.reconstruction.runtime_terrain_bvh import (
    QueryBounds, TerrainSelection, select_regular_triangles,
)
from tyres.reconstruction.runtime_terrain_grid_replay import GridReplay, replay_grid_visits


@dataclass(frozen=True)
class PreparedTerrainSelection:
    traversal: TerrainSelection
    grid: GridReplay


def select_prepared_terrain(
    nodes: bytes, primitives: bytes, vertices: bytes,
    material_heights: bytes, query: QueryBounds,
    positions_xyz: Sequence[tuple[float, float, float]],
    query_y: float, origin_x: float, origin_z: float, spacing: float,
    reciprocal_ss: Callable[[float], float],
) -> PreparedTerrainSelection:
    """Return ordered ordinary triangles plus the visited 7×7 grid updates."""
    traversal = select_regular_triangles(nodes, primitives, vertices, query)
    grid = replay_grid_visits(
        traversal.grid_primitive_visits, primitives, vertices,
        material_heights, positions_xyz, query_y, origin_x, origin_z,
        spacing, reciprocal_ss,
    )
    return PreparedTerrainSelection(traversal, grid)
