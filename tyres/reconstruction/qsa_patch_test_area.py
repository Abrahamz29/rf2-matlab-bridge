"""ModMode 99f260 patch-test area and initial 13-sample load density.

This is the preparation before the native cross-test fallback and PatchV1 D
interpolation. It needs completed contact-test plane loads as inputs.
"""

from __future__ import annotations

import math
from typing import Sequence


TAU = 6.283185307179586


def patch_profile_area(profile: Sequence[tuple[float, float]], sections: int) -> tuple[float, ...]:
    """Return native half-neighbor surface areas for the profile nodes [m²].

    Profile tuples are axial X and radial Y in metres. The source computes
    each adjacent segment's half-length times mean circumference/section.
    """
    points = tuple((float(x), float(y)) for x, y in profile)
    if len(points) < 2 or not isinstance(sections, int) or sections < 1:
        raise ValueError("At least two profile nodes and positive sections required")
    if not all(math.isfinite(x) and math.isfinite(y) for x, y in points):
        raise ValueError("Finite profile coordinates required")
    area = []
    for i, (x, y) in enumerate(points):
        local = 0.0
        if i:
            px, py = points[i - 1]
            dx = px - x
            dy = py - y
            local = math.sqrt(dy * dy + dx * dx) * 0.5 * (
                ((abs(y) + abs(py)) * 0.5 * TAU) / sections
            )
        if i + 1 < len(points):
            nx, ny = points[i + 1]
            dx = nx - x
            dy = ny - y
            local = local + math.sqrt(dy * dy + dx * dx) * 0.5 * (
                ((abs(ny) + abs(y)) * 0.5 * TAU) / sections
            )
        area.append(local)
    return tuple(area)


def initial_patch_load_density(
    profile: Sequence[tuple[float, float]],
    sections: int,
    plane_loads: Sequence[Sequence[float]],
) -> tuple[tuple[float, ...], ...]:
    """Scale each node's thirteen state+0x90 values by its inverse area.

    The output corresponds only to the first assignment to the contact-test
    node's +0x18 field at 99f260; later fallback/fill rules are separate.
    """
    area = patch_profile_area(profile, sections)
    if len(plane_loads) != len(area) or any(len(row) != 13 for row in plane_loads):
        raise ValueError("Expected thirteen plane loads for each profile node")
    result = []
    for local, row in zip(area, plane_loads):
        inverse = 0.0 if local <= 0.0 else 1.0 / local
        values = tuple(float(value) for value in row)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Finite plane loads required")
        result.append(tuple(inverse * value for value in values))
    return tuple(result)
