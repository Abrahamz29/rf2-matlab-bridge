"""Observed pressure/anchor/plane contributions in Dedicated FUN_140097300.

Explicit geometry and coefficients only: mesh construction, gas state and the
preceding force-building helpers remain outside this module.
"""
import math

from .qsa_native_crt_trig import sin_cos as _qsa_sin_cos


def _vec(value):
    result=tuple(float(v) for v in value)
    if len(result)!=3 or not all(math.isfinite(v) for v in result):raise ValueError('Finite3-vector required')
    return result


def pressure_quad(a,b,c,d,pressure,initial_forces=None):
    """Four native triangle contributions, each cross product * pressure/12.

    a=current node, b=neighbor pointer+0x50, c=+0x58, d=+0x60.
    Pressure is the signed pre-division native value: inner layer uses -param2,
    outer layer state+0x38. No arbitrary quad triangulation is substituted.
    """
    a,b,c,d=map(_vec,(a,b,c,d))
    if not math.isfinite(pressure):raise ValueError('Finite signed pressure required')
    out=[list(_vec(v)) for v in initial_forces] if initial_forces is not None else [[0.,0.,0.] for _ in range(4)]
    if len(out)!=4:raise ValueError('Four initial force vectors required')
    ab=tuple(v-u for u,v in zip(a,b));ac=tuple(v-u for u,v in zip(a,c));ad=tuple(v-u for u,v in zip(a,d))
    bc=tuple(v-u for u,v in zip(b,c));bd=tuple(v-u for u,v in zip(b,d))
    factor=pressure*0.08333333333333333
    for u,v,indices in [(ab,ac,(0,1,2)),(ac,ad,(0,2,3)),(ab,ad,(0,1,3)),(bc,bd,(1,2,3))]:
        contribution=(factor*(v[2]*u[1]-u[2]*v[1]),factor*(u[2]*v[0]-v[2]*u[0]),factor*(v[1]*u[0]-u[1]*v[0]))
        for i in indices:
            for axis in range(3):out[i][axis]=contribution[axis]+out[i][axis]
    return tuple(tuple(v) for v in out)


def anchor_force(position,inner_geometry,outer_geometry,*,layer_index,layer_count,
                 section_index,section_count,stiffness,initial_force=(0.,0.,0.)):
    """Native node+c8 positional tether; inner geometry+e8/f0 to outer+0/8.

    Geometry contains two source coordinates. Native second coordinate is
    revolved into y/z with cos/sin(section_angle). Physical anchoring name is
    intentionally neutral until its parameter mapping is established.
    """
    position=_vec(position);initial_force=_vec(initial_force)
    if len(inner_geometry)!=2 or len(outer_geometry)!=2:raise ValueError('Two geometry coordinates required')
    if not all(math.isfinite(v) for v in (*inner_geometry,*outer_geometry,stiffness)):raise ValueError('Finite geometry/stiffness required')
    if stiffness<0:raise ValueError('Nonnegative stiffness required')
    if not isinstance(layer_count,int) or layer_count<1 or not 0<=layer_index<layer_count:raise ValueError('Invalid layer')
    if not isinstance(section_count,int) or section_count<1 or not 0<=section_index<section_count:raise ValueError('Invalid section')
    angle=(section_index*6.283185307179586)/section_count
    t=0.0 if layer_count==1 else layer_index/(layer_count-1)
    x=(outer_geometry[0]-inner_geometry[0])*t+inner_geometry[0]
    radial=(outer_geometry[1]-inner_geometry[1])*t+inner_geometry[1]
    sine,cosine=_qsa_sin_cos(angle)
    target=(x,radial*cosine,radial*sine)
    return ((target[0]-position[0])*stiffness+initial_force[0],
            stiffness*(target[1]-position[1])+initial_force[1],
            stiffness*(target[2]-position[2])+initial_force[2])


def plane_penalty(position,normal,offset,stiffness,initial_force=(0.,0.,0.)):
    """Final outer-layer plane penalty; returns updated force and scalar magnitude.

    Caller must supply the native normal without implicit normalization. Native
    depth dot-product order is y*ny + x*nx + z*nz. The stored scalar slot+0x90
    is reset to zero whenever depth<=0.
    """
    position=_vec(position);normal=_vec(normal);initial_force=_vec(initial_force)
    if not math.isfinite(offset) or not math.isfinite(stiffness) or stiffness<0:raise ValueError('Finite offset/nonnegative stiffness required')
    depth=offset-((position[1]*normal[1]+position[0]*normal[0])+position[2]*normal[2])
    if depth<=0:return initial_force,0.0
    magnitude=depth*stiffness
    return tuple(magnitude*n+f for n,f in zip(normal,initial_force)),magnitude
