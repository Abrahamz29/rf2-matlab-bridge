"""Enabled 9ac770 prefix: refreshed lookup/inertia before collision.

No drift is applied here. The first update preserves momentum, the second
preserves the resulting angular velocity after replacing sector inertia.
"""
from dataclasses import dataclass, replace
import math
import struct

from .runtime_inertia_update import force_phase_angular_velocity
from .runtime_rigid_ring import RigidRingState, _validate


@dataclass(frozen=True)
class CollisionRingPreparation:
    state: RigidRingState
    cached_inertia: tuple
    mass: float
    force: tuple = (0.0, 0.0, 0.0)
    torque: tuple = (0.0, 0.0, 0.0)


def prepare_collision_ring(prior, runtime52, *, old_cached_inertia,
                           sector_inertias, base_mass, sector_removed_masses):
    """Use explicit updated float32 lookup and eight current sector records."""
    _validate(prior)
    if (len(runtime52) != 52 or len(old_cached_inertia) != 3 or
            len(sector_inertias) != 8 or any(len(v) != 3 for v in sector_inertias) or
            len(sector_removed_masses) != 8):
        raise ValueError('52 lookup floats and eight sector inertia/mass records required')
    values = (*runtime52, *old_cached_inertia, base_mass, *sector_removed_masses,
              *(x for row in sector_inertias for x in row))
    if not all(map(math.isfinite, values)):
        raise ValueError('Finite prepared lookup/inertia/mass values required')
    if any(struct.unpack('<f', struct.pack('<f', x))[0] != x for x in runtime52):
        raise ValueError('Updated lookup must already be binary32')
    o = prior.orientation
    axes = tuple(tuple(o[3 * r + c] for r in range(3)) for c in range(3))
    first = force_phase_angular_velocity(
        runtime52=runtime52, old_material_inertia=old_cached_inertia,
        axis_a=axes[0], axis_b=axes[1], axis_c=axes[2],
        angular_momentum=prior.momentum)
    cached = []
    for axis in range(3):
        value = sector_inertias[0][axis] + 0.0
        for row in sector_inertias[1:]:
            value = value + row[axis]
        cached.append(value)
    second = force_phase_angular_velocity(
        runtime52=runtime52, old_material_inertia=cached,
        axis_a=axes[0], axis_b=axes[1], axis_c=axes[2],
        angular_momentum=prior.momentum)
    wx, wy, wz = first['angular_velocity']
    local = ((wx * o[0] + wy * o[3]) + wz * o[6],
             (wy * o[4] + o[1] * wx) + wz * o[7],
             (wy * o[5] + o[2] * wx) + wz * o[8])
    u, v, w = (local[i] * second['principal_inertia'][i] for i in range(3))
    momentum = ((o[1] * v + o[0] * u) + o[2] * w,
                (v * o[4] + u * o[3]) + w * o[5],
                (v * o[7] + u * o[6]) + w * o[8])
    mass = base_mass
    for value in sector_removed_masses:
        mass = mass - value
    if mass <= 0.0:
        raise ValueError('Positive remaining ring mass required')
    world = second['inverse_world_inertia']
    state = replace(prior, angular_velocity=first['angular_velocity'],
                    principal_inertia=second['principal_inertia'],
                    inverse_principal_inertia=second['reciprocal_inertia'],
                    inverse_world_inertia=tuple(world[r][s] for r, s in
                        ((0, 0), (0, 1), (1, 1), (0, 2), (1, 2), (2, 2))),
                    momentum=momentum, inverse_mass=1.0 / mass)
    _validate(state)
    return CollisionRingPreparation(state, tuple(cached), mass)
