"""Ordered first-branch grid/segment attempts in ModMode ``98f150``.

This connects the six prepared ``aaac90`` row-query buckets with all 36
7x7-grid cells and their two pointer-selected triangles. It deliberately
stops before the segment/plane intersection and contact-pool mutations.
Inputs must come from one collision invocation for native parity claims.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .runtime_grid_row_broadphase import RowQuery
from .runtime_terrain_grid_selector import select_grid_cell


@dataclass(frozen=True)
class GridCandidateAttempt:
    row: int
    column: int
    triangle_index: int
    triangle_vertices: tuple[int, int, int]
    segment_index: int
    pool_index: int
    diagonal_sum: bool
    diagonal_threshold: float


def grid_candidate_schedule(
    row_queries: Sequence[RowQuery],
    surface_pointers: Sequence[int],
    vertices_xyz: Sequence[tuple[float, float, float]],
    segment_to_pool: Sequence[int],
) -> tuple[GridCandidateAttempt, ...]:
    """Enumerate row, column, triangle, then ordered segment attempts.

    Source ``0x14098f150.c`` lines 605–811 skips cells whose corresponding
    column bucket is empty. For a nonempty bucket it chooses the diagonal by
    pointer equality and visits both triangles before advancing the column.
    ``segment_to_pool`` is the native ``e08`` inverse map, not the broadphase
    result order or the ``e00`` map.
    """
    if len(row_queries) != 6 or len(segment_to_pool) != 504:
        raise ValueError("Six row queries and 504 segment-to-pool entries required")
    if len(surface_pointers) != 49 or len(vertices_xyz) != 49:
        raise ValueError("Prepared 49-point grid required")
    attempts = []
    for row, query in enumerate(row_queries):
        if query.row != row or len(query.buckets) != 6:
            raise ValueError("Row-query order or six-column buckets differ")
        if any(type(index) is not int or not 0 <= index < 504
               for index in query.segment_indices):
            raise ValueError("Row-query segment index outside prepared pool")
        returned = set(query.segment_indices)
        for column, bucket in enumerate(query.buckets):
            if not bucket:
                continue
            selection = select_grid_cell(row, column, surface_pointers, vertices_xyz)
            for triangle_index, triangle in enumerate(selection.triangles):
                for segment_index in bucket:
                    if type(segment_index) is not int or not 0 <= segment_index < 504:
                        raise ValueError("Segment index outside prepared pool")
                    if segment_index not in returned:
                        raise ValueError("Column bucket contains an unreturned segment")
                    pool_index = segment_to_pool[segment_index]
                    if type(pool_index) is not int or not 0 <= pool_index < 504:
                        raise ValueError("Invalid e08 segment-to-pool entry")
                    attempts.append(GridCandidateAttempt(
                        row, column, triangle_index, triangle,
                        segment_index, pool_index,
                        selection.diagonal_sum, selection.diagonal_threshold,
                    ))
    return tuple(attempts)
