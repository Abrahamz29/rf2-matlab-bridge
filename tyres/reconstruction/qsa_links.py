"""Axial link contribution observed in Dedicated FUN_140097300.

Only the four-neighbor spring/damper loop is represented. Network construction,
material-to-coefficient conversion and all other structural forces remain external.
"""
import math


def axial_force(extension, rest_length, tension_stiffness, compression_stiffness,
                tension_fraction=0.0, compression_fraction=0.0,
                blend=0.5, bypass_transition=False):
    """Signed force along the link; transition fractions are explicit inputs.

Native node coefficient slots relative to pdVar16: rest[-2], tension[-1],
compression[0], bypass byte[1]. State fractions: +0x130/+0x138, blend +0x140.
No mapping to TGM parameter names is asserted here.
"""
    values=(extension,rest_length,tension_stiffness,compression_stiffness,
            tension_fraction,compression_fraction,blend)
    if not all(math.isfinite(v) for v in values):
        raise ValueError('Finite link coefficients required')
    if rest_length<=0 or min(tension_stiffness,compression_stiffness)<0:
        raise ValueError('Positive rest length and nonnegative stiffness required')
    if tension_fraction<0 or compression_fraction>0:
        raise ValueError('Transition fractions must bracket zero')
    compression=extension<0
    stiffness=compression_stiffness if compression else tension_stiffness
    fraction=compression_fraction if compression else tension_fraction
    if bypass_transition or fraction==0:
        return extension*stiffness
    threshold=rest_length*fraction
    middle=(tension_stiffness-compression_stiffness)*blend+compression_stiffness
    within=extension>=threshold if compression else extension<=threshold
    if within:
        return (((extension*0.5)/threshold)*(stiffness-middle)+middle)*extension
    return (stiffness+middle)*threshold*0.5+(extension-threshold)*stiffness


def link_force(position_a, position_b, velocity_a, velocity_b, *, damping=0.0, **coefficients):
    """Return equal-and-opposite vectors; elastic and damping terms kept separate."""
    vectors=(position_a,position_b,velocity_a,velocity_b)
    if any(len(v)!=3 or not all(math.isfinite(x) for x in v) for v in vectors):
        raise ValueError('Finite three-dimensional vectors required')
    if not math.isfinite(damping) or damping<0:
        raise ValueError('Nonnegative damping required')
    delta=tuple(b-a for a,b in zip(position_a,position_b))
    length=math.sqrt(delta[0]*delta[0]+delta[1]*delta[1]+delta[2]*delta[2])
    if length==0:raise ValueError('Coincident link endpoints')
    inv=1.0/length
    normal=tuple(inv*x for x in delta)
    elastic=axial_force(length-coefficients['rest_length'],**coefficients)
    relative=tuple(b-a for a,b in zip(velocity_a,velocity_b))
    viscous=((relative[0]*normal[0]+relative[1]*normal[1])+relative[2]*normal[2])*damping
    force=tuple(elastic*n+viscous*n for n in normal)
    return force,tuple(-f for f in force)
