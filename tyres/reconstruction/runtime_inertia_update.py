"""9ac770/ab41f0 lookup-to-force-phase angular velocity update.

Only the first inertia update, which preserves angular momentum. The later
ab4180 update preserves this velocity and is not a time-integration step.
"""
import math


def force_phase_angular_velocity(*, runtime52, old_material_inertia,
                                 axis_a, axis_b, axis_c, angular_momentum):
    """Return every intermediate; axes are columns of the world orientation.

    Input lookup is the UPDATED 52-float table; lookup itself used OLD omega.
    old_material_inertia is runtime f70/f78/f80, momentum is f20/f28/f30.
    Finite/nonzero guards are offline admission, not native exception emulation.
    """
    if len(runtime52) != 52:
        raise ValueError('52 updated runtime values required')
    vectors = tuple(tuple(v) for v in
                    (old_material_inertia, axis_a, axis_b, axis_c, angular_momentum))
    if any(len(v) != 3 for v in vectors) or not all(
            math.isfinite(x) for v in vectors for x in v):
        raise ValueError('Finite three-component inertia/orientation/momentum required')
    old, a, b, c, momentum = vectors
    principal = tuple(float(runtime52[5+i])-old[i] for i in range(3))
    if any(not math.isfinite(x) or x == 0 for x in principal):
        raise ValueError('Finite nonzero principal inertia required')
    reciprocal = tuple(1./x for x in principal)
    orientation = tuple(zip(a,b,c))
    inverse = [[0.]*3 for _ in range(3)]
    for r in range(3):
        for s in range(r,3):
            terms = tuple(orientation[s][k]*(orientation[r][k]*reciprocal[k])
                          for k in range(3))
            value = (terms[1]+terms[0])+terms[2]
            inverse[r][s] = value; inverse[s][r] = value
    x,y,z = momentum
    xx,xy,xz = inverse[0]; _,yy,yz = inverse[1]; zz = inverse[2][2]
    omega = ((x*xx+y*xy)+z*xz, (y*yy+x*xy)+z*yz, (x*xz+y*yz)+z*zz)
    if not all(math.isfinite(v) for row in inverse for v in row) or not all(map(math.isfinite,omega)):
        raise ValueError('Nonfinite angular velocity update')
    return dict(principal_inertia=principal,reciprocal_inertia=reciprocal,
                inverse_world_inertia=tuple(map(tuple,inverse)),angular_velocity=omega)
