"""Case-0 LookupV2 profile directions from the outer structural surface.

This is the bounded 99f260 face loop. It consumes a solved node state; it
does not solve that state or generate a QSA lookup by itself.
"""
from __future__ import annotations

import math
import struct

from .qsa_feedback import native_acos_unit_interval
from .qsa_initialization import build_mesh


def _native_acos_signed(value: float) -> float:
    """55d75c branch for finite negative/positive arguments in [-1, 1]."""
    if not math.isfinite(value) or not -1.0 <= value <= 1.0:
        raise ValueError("Finite acos argument in [-1,1] required")
    if value >= 0.0:
        return native_acos_unit_interval(value)
    absolute = -value
    if absolute < 2.0 ** -56:
        return 1.5707963267948966
    if absolute < 0.5:
        squared = absolute * absolute
        numerator = ((((((squared * 4.82901920344787e-05 +
                         0.0010924269723507467) * squared -
                        0.054998980923568586) * squared +
                       0.27555817525693765) * squared -
                      0.4450172168676356) * squared +
                     0.22748583555693502) * squared)
        denominator = ((((squared * 0.10586942208720437 -
                         0.9436391370324927) * squared +
                        2.76568859157271) * squared -
                       3.2843150572095867) * squared +
                      1.3649150133416104)
        ratio = numerator / denominator
        return 1.5707963267948966 - (value -
                                      (6.123233995736766e-17 - ratio * value))
    if absolute == 1.0:
        return 3.141592653589793
    squared = (1.0 - absolute) * 0.5
    root = math.sqrt(squared)
    numerator = ((((((squared * 4.82901920344787e-05 +
                     0.0010924269723507467) * squared -
                    0.054998980923568586) * squared +
                   0.27555817525693765) * squared -
                  0.4450172168676356) * squared +
                 0.22748583555693502) * squared)
    denominator = ((((squared * 0.10586942208720437 -
                     0.9436391370324927) * squared +
                    2.76568859157271) * squared -
                   3.2843150572095867) * squared +
                  1.3649150133416104)
    ratio = numerator / denominator
    return 3.141592653589793 - ((ratio * root -
                                  6.123233995736766e-17) + root) * 2.0


def _normalise(x: float, y: float, z: float) -> tuple[float, float, float]:
    length_squared = y * y + x * x + z * z
    if length_squared == 0.0:
        return x, y, z
    reciprocal = 1.0 / math.sqrt(length_squared)
    return reciprocal * x, y * reciprocal, z * reciprocal


def profile_direction(center: tuple[float, float, float],
                      neighbors: tuple[tuple[float, float, float] | None, ...],
                      angle_arguments: list[float] | None = None,
                      ) -> tuple[float, float, float]:
    """Return angle-weighted average of 12 possible face normals.

    The eight neighbor slots follow the native clockwise stencil. First use
    pairs (i,i+1) for i=0..7, then (0,2),(2,4),(4,6),(6,0).
    """
    if len(center) != 3 or len(neighbors) != 8:
        raise ValueError("Center and eight neighbor slots required")
    if any(not math.isfinite(v) for v in center) or any(
            point is not None and (len(point) != 3 or
                                   any(not math.isfinite(v) for v in point))
            for point in neighbors):
        raise ValueError("Finite positions required")
    total = weighted_x = weighted_y = weighted_z = 0.0
    for stride in (1, 2):
        for i in range(0, 8, stride):
            a, b = neighbors[i], neighbors[(i + stride) & 7]
            if a is None or b is None:
                continue
            ax, ay, az = (a[k] - center[k] for k in range(3))
            bx, by, bz = (b[k] - center[k] for k in range(3))
            nx = by * az - bz * ay
            ny = bz * ax - bx * az
            nz = bx * ay - by * ax
            ax, ay, az = _normalise(ax, ay, az)
            bx, by, bz = _normalise(bx, by, bz)
            nx, ny, nz = _normalise(nx, ny, nz)
            argument = (bx * ax + ay * by) + bz * az
            if angle_arguments is not None:
                angle_arguments.append(argument)
            weight = _native_acos_signed(argument)
            total = total + weight
            weighted_x = weighted_x + weight * nx
            weighted_y = weighted_y + weight * ny
            weighted_z = weighted_z + weight * nz
    if total <= 0.0:
        return 0.0, -1.0, 0.0
    reciprocal = 1.0 / total
    return reciprocal * weighted_x, reciprocal * weighted_y, reciprocal * weighted_z


def equal_binary64(a: float, b: float) -> bool:
    return struct.pack("<d", a) == struct.pack("<d", b)


def lookup_profile_from_solved_state(positions, inner_geometry, outer_geometry,
                                     *, section_count: int, layer_count: int,
                                     ) -> tuple[float, ...]:
    """Pack the Case-0 outer section's four LookupV2 doubles per node.

    The supplied positions must be the solved structural state before the
    controller's optional display expansion. This function does not solve QSA.
    The record describes the outer surface regardless of interior mesh layers.
    """
    if layer_count < 2:
        raise ValueError("LookupV2 requires separate inner and outer mesh layers")
    mesh = build_mesh(inner_geometry, outer_geometry,
                      section_count=section_count, layer_count=layer_count)
    positions = tuple(tuple(row) for row in positions)
    if len(positions) != len(mesh):
        raise ValueError("Solved state and mesh node counts differ")
    count = len(mesh) // (section_count * layer_count)
    packed = []
    for profile in range(count):
        index = (layer_count - 1) * count + profile  # section 0, outer layer
        center = positions[index]
        direction = profile_direction(center, tuple(
            positions[neighbor] if neighbor is not None else None
            for neighbor in mesh[index].neighbors))
        packed.extend((center[0], center[1], direction[0], direction[1]))
    return tuple(packed)
