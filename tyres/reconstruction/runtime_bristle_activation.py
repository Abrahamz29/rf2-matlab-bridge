"""Prepared state0→1 activation, ModMode989870 ASM98c7f3..98ca09."""
from dataclasses import dataclass
import math
import struct


@dataclass(frozen=True)
class ActivationResult:
    next_state: int
    anchor: tuple
    contact_fraction: float
    backward_time: float
    local_displacement: tuple
    history: float
    stored_history_float32: float
    effective_load: float
    trial_tangent_force: tuple
    tangent_force: tuple
    damping_power: float
    clamped: bool
    clamp_factor: float | None
    world_force: tuple
    world_torque: tuple


def activate_bristle(*,contact_point,ring_center,tangent0,normal,tangent1,
                      tangent_velocity,normal_velocity,penetration,dt,spring,damping,
                      normal_load,static_coefficient,static_curve_value,material_1c0,
                      material_1b8,static_adhesion_scale,static_relaxation):
    """Activate an admitted state0 contact; caller controls outer admission.

    World positions/displacement metres, velocities m/s, dt seconds, springs
    N/m and damping Ns/m. Native penetration sign is retained. The static
    history's coefficient producers remain explicit and are not mapped to TGM
    names. Final state is1 even when force is clamped. Clamp does NOT rewrite
    the anchor, unlike selected existing-contact sliding branches.
    """
    vectors=tuple(tuple(float(v) for v in row) for row in (contact_point,ring_center,tangent0,normal,tangent1))
    pairs=tuple(tuple(float(v) for v in row) for row in (tangent_velocity,spring,damping))
    if any(len(row)!=3 or not all(map(math.isfinite,row)) for row in vectors):raise ValueError('Finite world3-vectors required')
    if any(len(row)!=2 or not all(map(math.isfinite,row)) for row in pairs):raise ValueError('Finite tangent pairs required')
    values=(normal_velocity,penetration,dt,normal_load,static_coefficient,static_curve_value,material_1c0,material_1b8,static_adhesion_scale,static_relaxation)
    if not all(map(math.isfinite,values)) or dt<=0:raise ValueError('Finite prepared values and positive dt required')
    point,center,t0,n,t1=vectors;velocity,k,c=pairs
    if normal_velocity*penetration<0:
        a=max(-1.,penetration/(normal_velocity*dt));tau=a*dt;fraction=a+1.
        u0=tau*velocity[0];un=tau*normal_velocity;u1=tau*velocity[1]
        anchor=tuple(((t0[i]*u0+n[i]*un)+t1[i]*u1)+point[i] for i in range(3))
    else:
        tau=0.;fraction=1.;u0=0.;un=0.;u1=0.;anchor=point
    history=((static_curve_value*material_1c0+material_1b8)*static_adhesion_scale)*(static_relaxation*fraction)
    load=max(normal_load-history,0.)
    trial=(u0*k[0]-velocity[0]*c[0],u1*k[1]-velocity[1]*c[1])
    power=(velocity[1]*(velocity[1]*c[1])+velocity[0]*(velocity[0]*c[0]))*(1.-fraction)
    cap=load*static_coefficient;squared=trial[1]*trial[1]+trial[0]*trial[0]
    clamped=cap*cap<squared;factor=None;force=trial
    if clamped:
        factor=cap/math.sqrt(squared);force=(trial[0]*factor,trial[1]*factor)
    world=tuple(normal_load*n[i]+t0[i]*force[0]+t1[i]*force[1] for i in range(3))
    arm=tuple(a-b for a,b in zip(anchor,center))
    torque=(world[2]*arm[1]-world[1]*arm[2],world[0]*arm[2]-world[2]*arm[0],world[1]*arm[0]-world[0]*arm[1])
    if not all(map(math.isfinite,(*anchor,history,load,*trial,*force,power,*world,*torque))):raise ValueError('Nonfinite activation arithmetic')
    try:stored=struct.unpack('<f',struct.pack('<f',history))[0]
    except OverflowError:raise ValueError('History exceeds native float32 finite admission domain') from None
    return ActivationResult(1,anchor,fraction,tau,(u0,un,u1),history,stored,load,trial,force,power,clamped,factor,world,torque)
