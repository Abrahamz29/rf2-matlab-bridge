"""Explicit operating point for the bounded R1 flat-terrain runtime."""

from __future__ import annotations

from dataclasses import dataclass, field
import math


@dataclass(frozen=True)
class R1FlatTerrain:
    triangles: tuple = (
        ((10000000.0, 0.0, 10000000.0),
         (-10000000.0, 0.0, 10000000.0),
         (-10000000.0, 0.0, -10000000.0)),
        ((-10000000.0, 0.0, -10000000.0),
         (10000000.0, 0.0, -10000000.0),
         (10000000.0, 0.0, 10000000.0)),
    )
    flags: tuple[int, int] = (7, 3)
    material_ids: tuple[int, int] = (0, 0)

    def __post_init__(self):
        if (len(self.triangles) != 2 or len(self.flags) != 2 or
                len(self.material_ids) != 2 or
                any(len(triangle) != 3 or any(len(vertex) != 3 or
                    not all(math.isfinite(x) for x in vertex)
                    for vertex in triangle) for triangle in self.triangles) or
                any(not 0 <= f < 256 for f in self.flags) or
                any(not 0 <= m < 256 for m in self.material_ids)):
            raise ValueError('Two finite bounded flat terrain triangles required')


@dataclass(frozen=True)
class R1OperatingPoint:
    nominal_radius_m: float = 0.325
    thermal_reference_radius_m: float = 0.375
    deflection_m: float = 0.05
    longitudinal_velocity_m_s: float = 20.0
    slip_ratio: float = 0.5
    gauge_pressure_pa: float = 150000.0
    gas_temperature_k: float = 298.15
    degradation_history_rate: float = 1.3333333333333332e-06
    cp_boundary_policy: tuple[float, float, float, float] = (
        1.0, -3.4028234663852886e38, 1.0, 3.4028234663852886e38)
    thermal_enabled: bool = True
    wear_enabled: bool = True
    rigid_ring_enabled: bool = True
    terrain: R1FlatTerrain = field(default_factory=R1FlatTerrain)
    lateral_velocity_m_s: float = 0.0
    camber_deg: float = 0.0

    def __post_init__(self):
        values = (self.nominal_radius_m, self.thermal_reference_radius_m,
                  self.deflection_m,
                  self.longitudinal_velocity_m_s, self.slip_ratio,
                  self.gauge_pressure_pa, self.gas_temperature_k,
                  self.degradation_history_rate, self.lateral_velocity_m_s,
                  self.camber_deg, *self.cp_boundary_policy)
        if (not all(math.isfinite(x) for x in values) or
                self.nominal_radius_m <= 0 or self.thermal_reference_radius_m <= 0 or
                self.deflection_m < 0 or
                self.gas_temperature_k <= 0 or self.gauge_pressure_pa <= 0):
            raise ValueError('Finite positive R1 operating point required')
        # Bounded forward-motion research subset, not a generic tTool domain.
        if not (0. <= self.longitudinal_velocity_m_s <= 50. and
                -1. <= self.slip_ratio <= 1. and
                abs(self.lateral_velocity_m_s) <= 3. and abs(self.camber_deg) <= 5.):
            raise ValueError('R1 subset requires speed 0..50 m/s, slip -1..1, lateral speed +/-3 m/s, camber +/-5 degrees')
        if self.longitudinal_velocity_m_s == 0. and (self.lateral_velocity_m_s != 0. or self.camber_deg != 0.):
            raise ValueError('Nonzero lateral/camber controls require positive longitudinal speed')
        if len(self.cp_boundary_policy) != 4:
            raise ValueError('Four Cp boundary policy values required')
        for flag in ('thermal_enabled', 'wear_enabled', 'rigid_ring_enabled'):
            if type(getattr(self, flag)) is not bool:
                raise ValueError('Explicit R1 physics flag required')
        if not isinstance(self.terrain, R1FlatTerrain):
            raise ValueError('Explicit R1 flat terrain required')
