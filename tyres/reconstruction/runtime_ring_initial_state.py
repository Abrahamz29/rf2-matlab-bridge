"""Rigid-ring initialization from explicit mass/inertia and prescribed motion."""
import math

from .runtime_rigid_ring import RigidRingState, _validate, _world_inverse


def initial_ring_state(*, mass, principal_inertia, position, velocity,
                       orientation, angular_velocity, rotation_counter):
    """Form world momentum/inverse inertia without advancing simulation time.

    The periodic rotation-repair counter is explicit initialization state;
    it is not inferred from a TGM or from observed forces.
    """
    if (len(principal_inertia) != 3 or len(position) != 3 or len(velocity) != 3 or
            len(orientation) != 9 or len(angular_velocity) != 3 or
            type(rotation_counter) is not int or not 0 <= rotation_counter <= 0xffffffff):
        raise ValueError('Complete rigid initialization and uint32 repair phase required')
    if not all(map(math.isfinite, (mass, *principal_inertia, *position, *velocity,
                                  *orientation, *angular_velocity))):
        raise ValueError('Finite rigid initialization required')
    if mass <= 0 or any(i <= 0 for i in principal_inertia):
        raise ValueError('Positive mass and principal inertias required')
    o = orientation
    wx, wy, wz = angular_velocity
    local = ((wx * o[0] + wy * o[3]) + wz * o[6],
             (wy * o[4] + o[1] * wx) + wz * o[7],
             (wy * o[5] + o[2] * wx) + wz * o[8])
    u, v, w = (local[i] * principal_inertia[i] for i in range(3))
    momentum = ((o[1] * v + o[0] * u) + o[2] * w,
                (v * o[4] + u * o[3]) + w * o[5],
                (v * o[7] + u * o[6]) + w * o[8])
    reciprocal = tuple(1.0 / i for i in principal_inertia)
    result = RigidRingState(tuple(position), tuple(velocity), tuple(orientation),
                            momentum, tuple(angular_velocity), 1.0 / mass,
                            tuple(principal_inertia), reciprocal,
                            _world_inverse(o, reciprocal), rotation_counter)
    _validate(result)
    return result
