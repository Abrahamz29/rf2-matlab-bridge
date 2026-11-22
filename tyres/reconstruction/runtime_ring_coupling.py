"""988a30 prepared ring/body coupling before rigid-body integration.

ASM operation order is retained. General rotation uses injected acos/sin
(host math defaults are not a native CRT bit-identity claim). No contact,
position or velocity integration is performed.
"""
from dataclasses import dataclass,replace
import math
import struct


@dataclass(frozen=True)
class CoupledBody:
    position: tuple
    velocity: tuple
    orientation: tuple  # row-major9
    angular_velocity: tuple
    force: tuple
    torque: tuple


@dataclass(frozen=True)
class RingCouplingResult:
    ring: CoupledBody
    body: CoupledBody | None
    sector_heat: tuple
    damping_power: float
    local_force: tuple
    local_torque: tuple
    world_force: tuple
    world_torque: tuple
    rotation_vector: tuple


def _validate(body):
    vectors=(body.position,body.velocity,body.angular_velocity,body.force,body.torque)
    if any(len(v)!=3 for v in vectors) or len(body.orientation)!=9:
        raise ValueError('Three-component vectors and row-major9 orientation required')
    if not all(math.isfinite(v) for vector in (*vectors,body.orientation) for v in vector):
        raise ValueError('Finite body fields required')


def ring_body_coupling(ring,body,*,dt,coefficients12,stiffness6,damping6,
                       sector_heat,previous_damping_power,acos=math.acos,sin=math.sin):
    """Coefficients1050..107c, stiffness1370..1398, damping13a0..13c8.

Null body is a literal no-op, preserving prior power and accumulators.
All six ring/body input accumulators are explicit; zero is not assumed.
    """
    if body is None:
        return RingCouplingResult(ring,None,tuple(sector_heat),previous_damping_power,(),(),(),(),())
    _validate(ring);_validate(body)
    if len(coefficients12)!=12 or len(stiffness6)!=6 or len(damping6)!=6 or len(sector_heat)!=8:
        raise ValueError('12 lookup coefficients,6 springs,6 dampers,8 sector heats required')
    if not all(map(math.isfinite,(*coefficients12,*stiffness6,*damping6,*sector_heat,dt,previous_damping_power))):
        raise ValueError('Finite prepared coupling inputs required')
    for k in coefficients12:
        try:quantized=struct.unpack('<f',struct.pack('<f',k))[0]
        except OverflowError:raise ValueError('Lookup coefficients must be binary32') from None
        if quantized!=k:raise ValueError('Lookup coefficients must already be binary32')
    O=ring.orientation;B=body.orientation
    A=[]
    for i in range(3):
        for j in range(3):
            x=O[3*i]*B[3*j];y=O[3*i+1]*B[3*j+1];z=O[3*i+2]*B[3*j+2]
            A.append((y+x)+z if (i,j) in ((0,1),(0,2),(1,0),(2,0)) else (x+y)+z)
    cosine=((A[4]+A[0])+A[8]-1.)*.5
    if abs(cosine)<1.:
        theta=acos(cosine);scale=theta/(sin(theta)*2.)
        rotation=((A[7]-A[5])*scale,(A[2]-A[6])*scale,(A[3]-A[1])*scale)
    else:rotation=(0.,0.,0.) if cosine>0 else (math.pi,0.,0.)
    def local(v):
        x,y,z=v
        return ((x*B[0]+y*B[3])+z*B[6],(y*B[4]+x*B[1])+z*B[7],(y*B[5]+x*B[2])+z*B[8])
    def world(v):
        x,y,z=v
        return ((B[1]*y+B[0]*x)+B[2]*z,(B[3]*x+B[4]*y)+B[5]*z,(B[6]*x+B[7]*y)+B[8]*z)
    delta=tuple(x-y for x,y in zip(ring.position,body.position))
    u=local(delta);v=local(tuple(x-y for x,y in zip(ring.velocity,body.velocity)))
    w=local(tuple(x-y for x,y in zip(ring.angular_velocity,body.angular_velocity)));a=local(rotation)
    k=coefficients12;s=stiffness6;d=damping6
    dv=tuple(v[i]*d[i] for i in range(3));dw=tuple(w[i]*d[i+3] for i in range(3))
    f=((k[1]*a[0]+k[0]*u[0])*s[0]+dv[0],
       (((k[2]*u[1]+k[3]*u[2])+k[4]*a[1])+k[5]*a[2])*s[1]+dv[1],
       ((((-k[3])*u[1]+k[2]*u[2])+(-k[5])*a[1])+k[4]*a[2])*s[2]+dv[2])
    t=((k[7]*a[0]+k[6]*u[0])*s[3]+dw[0],
       (((k[8]*u[1]+k[9]*u[2])+k[10]*a[1])+k[11]*a[2])*s[4]+dw[1],
       ((((-k[9])*u[1]+k[8]*u[2])+(-k[11])*a[1])+k[10]*a[2])*s[5]+dw[2])
    power=((w[0]*dw[0]+dw[1]*w[1])+dw[2]*w[2])+((v[0]*dv[0]+dv[1]*v[1])+dv[2]*v[2])
    fw=world(f);tw=world(t);x,y,z=delta;fx,fy,fz=fw
    correction=((z*fy-y*fz)+tw[0],(x*fz-z*fx)+tw[1],(y*fx-x*fy)+tw[2])
    updated_ring=replace(ring,force=tuple(old-force for old,force in zip(ring.force,fw)),
                         torque=tuple(old-change for old,change in zip(ring.torque,correction)))
    updated_body=replace(body,force=tuple(force+old for force,old in zip(fw,body.force)),
                         torque=tuple(torque+old for torque,old in zip(tw,body.torque)))
    _validate(updated_ring);_validate(updated_body)
    energy=power*dt;heats=tuple(energy+old for old in sector_heat)
    if not all(map(math.isfinite,(*heats,power))):raise ValueError('Nonfinite coupling result')
    return RingCouplingResult(updated_ring,updated_body,heats,power,f,t,fw,tw,rotation)
