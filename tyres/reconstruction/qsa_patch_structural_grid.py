"""Interpolate a solved structural LookupV2 grid for PatchV1 plane setup.

Records are 24 header doubles followed by four doubles per outer profile node
in pressure, temperature, squared-speed order. This module consumes solved
records; it does not produce them or the subsequent contact equilibrium.
"""
from __future__ import annotations

import math
from collections.abc import Sequence

from .qsa_patch_plane_prepare import prepare_plane_sweep


def case_grid_coordinate(case: int, axis_counts: tuple[int, int, int]) -> tuple[float, float, float]:
    """Eleven native patch cases, indexed 0..10; last four tilt the plane."""
    if type(case) is not int or case not in range(11):
        raise ValueError("Patch case index must be 0..10")
    if len(axis_counts) != 3 or any(type(n) is not int or n < 1 for n in axis_counts):
        raise ValueError("Three positive grid axis counts required")
    positions = [(n - 1) * 0.5 for n in axis_counts]
    if 1 <= case <= 6:
        axis = (case - 1) // 2
        positions[axis] = (axis_counts[axis] - 1) * (0.25 if case & 1 else 0.75)
    return tuple(positions)


def _bracket(position: float, count: int) -> tuple[int, int, float]:
    lower = int(position)
    upper = min(lower + 1, count - 1)
    return lower, upper, position - lower


def interpolate_outer_profile(records: Sequence[Sequence[float]], *,
                              axis_counts: tuple[int, int, int],
                              nodes: int, case: int,
                              profile_offset: int = 24) -> tuple[tuple[float, float], ...]:
    """Return axial X and radial Y from eight trilinear structural corners."""
    if type(nodes) is not int or nodes < 3 or len(records) != math.prod(axis_counts):
        raise ValueError("Full structural record grid and profile count required")
    if profile_offset not in (0, 24) or any(
            len(record) != profile_offset + 4 * nodes for record in records):
        raise ValueError("Each structural record needs 4*N profile doubles and optional 24-header")
    position = case_grid_coordinate(case, axis_counts)
    corners = tuple(_bracket(value, count)
                    for value, count in zip(position, axis_counts))
    result = []
    for node in range(nodes):
        xy = []
        for component in (0, 1):
            value = 0.0
            for pressure_choice in (0, 1):
                pi = corners[0][pressure_choice]
                pw = (1.0 - corners[0][2], corners[0][2])[pressure_choice]
                for temperature_choice in (0, 1):
                    ti = corners[1][temperature_choice]
                    tw = (1.0 - corners[1][2], corners[1][2])[temperature_choice]
                    for speed_choice in (0, 1):
                        si = corners[2][speed_choice]
                        sw = (1.0 - corners[2][2], corners[2][2])[speed_choice]
                        grid_index = ((pi * axis_counts[1] + ti) * axis_counts[2] + si)
                        value += (pw * tw * sw) * records[grid_index][
                            profile_offset + 4 * node + component]
            xy.append(value)
        result.append(tuple(xy))
    return tuple(result)


def projected_outer_profile(profile: Sequence[tuple[float, float]], *,
                            sections: int,
                            normal: tuple[float, float, float]) -> tuple[tuple[float, ...], ...]:
    """Project thirteen adjacent sections centred on the lowest radial point."""
    if type(sections) is not int or sections < 13 or len(normal) != 3 or not all(
            math.isfinite(value) for value in normal):
        raise ValueError("Valid sections and three-component plane normal required")
    nx, ny, nz = normal
    result = []
    for x, radius in profile:
        if not math.isfinite(x) or not math.isfinite(radius):
            raise ValueError("Finite structural outer coordinates required")
        row = []
        for circ in range(13):
            # Native indexes the wrapped global section (N-6..N-1,0..6),
            # so the first six arguments are positive angles near 2*pi.
            # Folding them to negative angles loses last-bit parity.
            angle = ((circ - 6) % sections) * (2.0 * math.pi) / sections
            # Native expression: (radial*cos(angle))*normalY + axial*normalX
            # + (radial*sin(angle))*normalZ, with zero terms retained.
            row.append((radius * math.cos(angle)) * ny + x * nx +
                       (radius * math.sin(angle)) * nz)
        result.append(tuple(row))
    return tuple(result)


def prepare_patch_from_grid(records: Sequence[Sequence[float]], *,
                            axis_counts: tuple[int, int, int], nodes: int,
                            case: int, sections: int,
                            normal: tuple[float, float, float]) -> dict:
    """Interpolate one case and produce its ten prepared plane tests."""
    profile = interpolate_outer_profile(records, axis_counts=axis_counts,
                                        nodes=nodes, case=case)
    projection = projected_outer_profile(profile, sections=sections, normal=normal)
    return {"outer_profile": profile, "projection": projection,
            **prepare_plane_sweep(projection),
            "input_scope": "completed structural grid supplied by caller; contact states remain unsolved"}


def prepare_patch_from_profiles(profiles: Sequence[Sequence[float]], *,
                                axis_counts: tuple[int, int, int], nodes: int,
                                case: int, sections: int,
                                normal: tuple[float, float, float]) -> dict:
    """Prepare Patch from solved 4*N profiles without inventing header words."""
    profile = interpolate_outer_profile(
        profiles, axis_counts=axis_counts, nodes=nodes, case=case,
        profile_offset=0)
    projection = projected_outer_profile(profile, sections=sections, normal=normal)
    return {"outer_profile": profile, "projection": projection,
            **prepare_plane_sweep(projection),
            "input_scope": "completed structural profiles supplied by caller; headers/contact states not supplied"}
