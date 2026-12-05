"""Prepare ten PatchV1 plane penetrations from one structural outer profile.

The caller supplies the thirteen circumferential plane projections for each
profile node after structural-grid interpolation and orientation. This stage
does not interpolate the structural grid or solve a contact test.
"""
from __future__ import annotations

import math
from typing import Sequence


def prepare_plane_sweep(projected: Sequence[Sequence[float]]) -> dict:
    """Return the native ten heights, nominal spacing and penetration rows.

    The extrema are over all projections and over both profile endpoints,
    respectively. The nominal spacing used by PatchD is distinct from the
    difference between consecutive imposed heights.
    """
    points = tuple(tuple(float(value) for value in row) for row in projected)
    if len(points) < 3 or any(len(row) != 13 for row in points):
        raise ValueError("Expected profile nodes by thirteen projections")
    if not all(math.isfinite(value) for row in points for value in row):
        raise ValueError("Plane projections must be finite")
    minimum = min(value for row in points for value in row)
    edge = min((*points[0], *points[-1]))
    extent = edge - minimum
    if extent <= 0.0:
        raise ValueError("Endpoint-to-lowest-plane extent must be positive")
    spacing = extent * 0.3 * (1.0 / 11.0)
    heights = tuple((test + 0.5) * (1.0 / 9.5) * 0.4 * extent + minimum
                    for test in range(10))
    penetrations = tuple(tuple(tuple(height - point for point in row)
                               for row in points) for height in heights)
    return {"minimum_projection_m": minimum,
            "minimum_endpoint_projection_m": edge,
            "nominal_deflection_step_m": spacing,
            "plane_heights_m": heights,
            "prepared_penetrations_m": penetrations,
            "input_scope": "structural outer projections supplied by caller"}
