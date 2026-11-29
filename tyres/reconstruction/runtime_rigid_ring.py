"""Prepared ab3d40 impulse and ab3790 rigid-ring drift, without caller forces.

Native matrix arithmetic and small-angle polynomials; general sin/cos remain
injectable host defaults. One captured impulse/drift pair matches 35/35 state
scalars per phase; see runtime-rigid-integration.md for scope and hashes.
"""
from dataclasses import dataclass,replace
import math


@dataclass(frozen=True)
class RigidRingState:
    position: tuple
    velocity: tuple
    orientation: tuple
    momentum: tuple
    angular_velocity: tuple
    inverse_mass: float
    principal_inertia: tuple
    inverse_principal_inertia: tuple
    inverse_world_inertia: tuple  # xx,xy,yy,xz,yz,zz (body60..88)
    rotation_counter: int


def _cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])


def _jmul(j,v,first_y=False,last_y=False):
    xx,xy,yy,xz,yz,zz=j;x,y,z=v
    return (((y*xy+x*xx) if first_y else (x*xx+y*xy))+z*xz,
            (y*yy+x*xy)+z*yz,((y*yz+x*xz) if last_y else (x*xz+y*yz))+z*zz)


def _validate(s):
    if any(len(v)!=3 for v in (s.position,s.velocity,s.momentum,s.angular_velocity,s.principal_inertia,s.inverse_principal_inertia)) or len(s.orientation)!=9 or len(s.inverse_world_inertia)!=6:
        raise ValueError('Rigid state shape mismatch')
    values=(*s.position,*s.velocity,*s.momentum,*s.angular_velocity,*s.principal_inertia,
            *s.inverse_principal_inertia,*s.orientation,*s.inverse_world_inertia,s.inverse_mass)
    if not all(map(math.isfinite,values)):raise ValueError('Finite rigid state required')
    if type(s.rotation_counter)!=int or not 0<=s.rotation_counter<=0xffffffff:raise ValueError('uint32 rotation counter required')


def impulse_step(state,dt,force,torque):
    """ab3d40: v+=(dt*inverseMass)*force; L+=dt*torque; omega=J*L."""
    _validate(state)
    if len(force)!=3 or len(torque)!=3 or not all(map(math.isfinite,(dt,*force,*torque))):raise ValueError('Finite impulse inputs required')
    scale=dt*state.inverse_mass
    velocity=tuple(scale*f+v for f,v in zip(force,state.velocity))
    momentum=tuple(dt*t+l for t,l in zip(torque,state.momentum))
    out=replace(state,velocity=velocity,momentum=momentum,angular_velocity=_jmul(state.inverse_world_inertia,momentum))
    _validate(out);return out


def _world_inverse(o,inv):
    scaled=[[o[r*3+k]*inv[k] for k in range(3)] for r in range(3)]
    return tuple((scaled[r][1]*o[s*3+1]+scaled[r][0]*o[s*3])+scaled[r][2]*o[s*3+2]
                 for r,s in ((0,0),(0,1),(1,1),(0,2),(1,2),(2,2)))


def _orthogonalize(o):
    a,b,c,d,e,f,g,h,i=o
    x=a+(i*e-h*f);y=(g*f-d*i)+b;z=(d*h-g*e)+c
    scale=.75-((x*x+y*y)+z*z)*.0625
    x=x*scale;y=scale*y;z=scale*z
    u=(c*h-b*i)+d;v=(a*i-c*g)+e;w=(b*g-a*h)+f
    scale=.75-((v*v+u*u)+w*w)*.0625
    u=u*scale;v=v*scale;w=w*scale
    return (x,y,z,u,v,w,w*y-v*z,z*u-w*x,v*x-y*u)


def _rotate(o,axis,angle,sin,cos):
    if abs(angle)<.0377:
        q=angle*angle
        omc=((q*.001388888888888889-.041666666666666664)*q+.5)*q
        c=1.-omc
        s=(((q*-.0001984126984126984+.008333333333333333)*q-.16666666666666666)*q+1.)*angle
    else:s=sin(angle);c=cos(angle);omc=1.-c
    x,y,z=axis;xm=x*omc;ym=y*omc
    xz=z*xm;xy=x*ym;yz=z*ym
    r=(x*xm+c,xy-z*s,xz+y*s,xy+z*s,y*ym+c,yz-x*s,xz-y*s,yz+x*s,(z*omc)*z+c)
    out=[]
    for i in range(3):
        for j in range(3):
            a=r[i*3]*o[j];b=r[i*3+1]*o[j+3];c=r[i*3+2]*o[j+6]
            out.append(((b+a) if (i,j) in ((0,1),(1,0),(1,2),(2,2)) else (a+b))+c)
    return tuple(out)


def drift_step(state,dt,*,sin=math.sin,cos=math.cos):
    """ab3790: position, higher-order rotation, periodic repair, J/omega refresh.

The momentum is first recomputed from current orientation/principal inertia
and omega, as native does. Inverse inertia is a separately prepared input.
    """
    _validate(state)
    if not math.isfinite(dt):raise ValueError('Finite dt required')
    o=state.orientation;wx,wy,wz=state.angular_velocity
    local=((wx*o[0]+wy*o[3])+wz*o[6],(wy*o[4]+o[1]*wx)+wz*o[7],(wy*o[5]+o[2]*wx)+wz*o[8])
    u,v,w=(local[i]*state.principal_inertia[i] for i in range(3))
    momentum=((o[1]*v+o[0]*u)+o[2]*w,(v*o[4]+u*o[3])+w*o[5],(v*o[7]+u*o[6])+w*o[8])
    omega=state.angular_velocity;j=state.inverse_world_inertia
    cross=_cross(omega,momentum);acc=_jmul(j,cross,last_y=True)
    left=_cross(acc,momentum);right=_cross(omega,cross)
    second=tuple(a+b for a,b in zip(left,right))
    projected=_jmul(j,second,first_y=True,last_y=True)
    correction=_cross(acc,omega);third=dt*.3333333333333333
    delta=tuple((a+b)*third-c for a,b,c in zip(correction,projected,acc))
    turn=_cross(delta,omega);sixth=dt*.16666666666666666;half=dt*.5
    effective=tuple((d+sixth*t)*half+w for d,t,w in zip(delta,turn,omega))
    x,y,z=effective;squared=(y*y+x*x)+z*z;counter=state.rotation_counter
    if squared!=0.:
        magnitude=math.sqrt(squared);inverse=1./magnitude
        axis=(inverse*x,y*inverse,z*inverse)
        o=_rotate(o,axis,dt*magnitude,sin,cos)
        counter=(counter-1)&0xffffffff
        if counter&0x7f==0:o=_orthogonalize(o)
    j=_world_inverse(o,state.inverse_principal_inertia)
    out=replace(state,position=tuple(dt*v+p for v,p in zip(state.velocity,state.position)),
                orientation=o,momentum=momentum,inverse_world_inertia=j,
                angular_velocity=_jmul(j,momentum),rotation_counter=counter)
    _validate(out);return out


def rigid_ring_step(state,dt,force,torque,**trig):
    return drift_step(impulse_step(state,dt,force,torque),dt,**trig)
