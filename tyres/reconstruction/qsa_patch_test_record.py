"""Completed PatchV1 test summary from a solved QSA state.

This covers the Y-up, zero tangential-target Patch cases 0..6. It supplies
the 16-double R precursor and load/volume pair needed by the ten-test case
producer. It does not interpret incomplete solver states as completed tests.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from .qsa_air_volume import air_volume
from .qsa_observers import ring_rotation
from .qsa_volume import sum_contact_normal_force


@dataclass(frozen=True)
class PatchTestSummary:
    header_first16: tuple[float, ...]
    load_volume: tuple[float, float]
    rotation: tuple[float, float, float]


def patch_test_summary(*, positions, masses, contact_loads, profile_factors,
                       inner_geometry, outer_geometry, section_count: int,
                       layer_count: int, pressure_pa: float,
                       outer_pressure_pa: float, carcass_temperature_k: float,
                       angular_speed_rad_s: float, rim_volume_m3: float,
                       completed: bool, atan2_fn, sin_cos_fn) -> PatchTestSummary:
    """Rebuild 99f260's Case0..6 summary from an admitted completed state."""
    if completed is not True:
        raise ValueError('Successful Patch contact solver result required')
    expected_nodes = section_count * layer_count * len(profile_factors)
    if (len(positions) != expected_nodes or len(masses) != expected_nodes or
            len(contact_loads) != expected_nodes or section_count < 13 or
            layer_count < 1 or len(inner_geometry) != len(outer_geometry) or
            len(inner_geometry) != len(profile_factors)):
        raise ValueError('Complete QSA state and matching profile required')
    scalars = (pressure_pa, outer_pressure_pa, carcass_temperature_k,
               angular_speed_rad_s, rim_volume_m3)
    if not all(math.isfinite(value) for value in scalars):
        raise ValueError('Finite Patch test settings required')
    ring = ring_rotation(positions, masses, profile_factors,
                         inner_geometry, outer_geometry,
                         section_count=section_count, layer_count=layer_count,
                         atan2_fn=atan2_fn, sin_cos_fn=sin_cos_fn)
    normal_angle = atan2_fn(0.0, 1.0)
    header = (ring.rotation[0],
              6.283185307179586 / section_count,
              pressure_pa - outer_pressure_pa,
              carcass_temperature_k,
              angular_speed_rad_s * angular_speed_rad_s,
              normal_angle,
              ring.rotation[2] + normal_angle,
              0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    volume = air_volume(
        positions, tuple(point[0] for point in inner_geometry),
        section_count=section_count, layer_count=layer_count,
        rim_volume=rim_volume_m3).volume
    load = sum_contact_normal_force(contact_loads)
    if len(header) != 16 or not all(math.isfinite(value)
                                   for value in (*header, load, volume)):
        raise ValueError('Finite Patch test summary required')
    return PatchTestSummary(header, (load, volume), ring.rotation)
