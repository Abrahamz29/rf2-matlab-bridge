"""Select the two prepared terrain triangles in the rF2 runtime grid cell.

This starts *after* the native grid sampler (0x140aac590) has filled its 7x7
vertex and opaque pointer arrays. It does not infer how that sampler chooses
terrain primitives or deforms the vertices.
"""

from dataclasses import dataclass
from math import isfinite
from typing import Sequence


@dataclass(frozen=True)
class GridCellSelection:
    diagonal_sum: bool
    diagonal_threshold: float
    triangles: tuple[tuple[int, int, int], tuple[int, int, int]]

    def contains_diagonal_side(self, x: float, z: float, triangle_index: int) -> bool:
        """Apply the native inclusive X+Z / X-Z half-cell gate."""
        if triangle_index not in (0, 1):
            raise ValueError("triangle_index must be 0 or 1")
        if not (isfinite(x) and isfinite(z)):
            raise ValueError("x and z must be finite")
        diagonal = x + z if self.diagonal_sum else x - z
        if self.diagonal_sum:
            return diagonal <= self.diagonal_threshold if triangle_index == 0 else diagonal >= self.diagonal_threshold
        return diagonal >= self.diagonal_threshold if triangle_index == 0 else diagonal <= self.diagonal_threshold


def select_grid_cell(
    row: int,
    column: int,
    surface_pointers: Sequence[int],
    vertices_xyz: Sequence[tuple[float, float, float]],
) -> GridCellSelection:
    """Select one of the 36 cells from prepared 7x7 row-major native arrays.

    ``surface_pointers`` are opaque native pointer values; only equality is
    used. Vertex components are (X, Y, Z), in the same frame as a candidate
    collision point. The selector does not compute vertex heights or normals.
    """
    if not (0 <= row < 6 and 0 <= column < 6):
        raise ValueError("row and column must be in 0..5")
    if len(surface_pointers) != 49 or len(vertices_xyz) != 49:
        raise ValueError("prepared grid arrays must contain exactly 49 entries")
    j = 7 * row + column
    diagonal_sum = surface_pointers[j + 1] == surface_pointers[j + 7]
    threshold_vertex = j + 1 if diagonal_sum else j
    x, _, z = vertices_xyz[threshold_vertex]
    if not (isfinite(x) and isfinite(z)):
        raise ValueError("diagonal threshold vertex must have finite X and Z")
    if diagonal_sum:
        return GridCellSelection(True, x + z, ((j + 1, j, j + 7), (j + 1, j + 7, j + 8)))
    return GridCellSelection(False, x - z, ((j, j + 7, j + 8), (j, j + 8, j + 1)))
