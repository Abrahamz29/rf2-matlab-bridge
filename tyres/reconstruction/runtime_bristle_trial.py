"""Prepared state1 bristle trial, ModMode140989870, without kinetic branch.

Positions in m, local tangent velocities m/s, springs N/m, damping Ns/m,
loads N, dimensionless static coefficient, power W, moment Nm. Basis vectors
are supplied native world directions; their signs/normalization are not changed.
Anchor is contact+68+j*18, contact point is the current projected patch point;
moment arm uses anchor minus ring center, NOT contact point minus ring center.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class BristleTrial:
    branch: str
    tangent_displacement: tuple | None
    tangent_trial_force: tuple | None
    damping_power: float | None
    static_capacity_squared: float | None
    threshold_residual: float | None
    world_force: tuple | None
    world_torque: tuple | None
    transition_to_state: int | None
    limitations: str


def sticking_trial(*,anchor,contact_point,ring_center,tangent0,normal,tangent1,
                   tangent_velocity,spring,damping,effective_load,normal_load,static_coefficient):
    """Only call for native packed bristle state1 (established sticking).

    Effective load controls admission/friction threshold; normal load is the
    separate native dVar8 used for the normal force. Equality enters sliding.
    No kinetic force, anchor rewrite, contact deletion or whole-state update is
    returned. Damping power is the trial diagnostic, not an integrated heat step.
    """
    vectors=tuple(tuple(float(v) for v in row) for row in (anchor,contact_point,ring_center,tangent0,normal,tangent1))
    pairs=tuple(tuple(float(v) for v in row) for row in (tangent_velocity,spring,damping))
    if any(len(row)!=3 or not all(map(math.isfinite,row)) for row in vectors):raise ValueError('Six finite world3-vectors required')
    if any(len(row)!=2 or not all(map(math.isfinite,row)) for row in pairs):raise ValueError('Two finite tangential components required')
    if not all(map(math.isfinite,(effective_load,normal_load,static_coefficient))):raise ValueError('Finite loads/coefficient required')
    anchor,point,center,t0,n,t1=vectors;velocity,stiffness,damper=pairs
    if effective_load<=0:
        return BristleTrial('nonpositive_effective_load',None,None,None,None,None,None,None,None,
                            'Native force branch bypassed; contact lifetime and other bristles remain outside this trial.')
    delta=tuple(a-p for a,p in zip(anchor,point))
    displacement=tuple(t[1]*delta[1]+t[0]*delta[0]+t[2]*delta[2] for t in (t0,t1))
    viscous=(velocity[0]*damper[0],velocity[1]*damper[1])
    force=(displacement[0]*stiffness[0]-viscous[0],displacement[1]*stiffness[1]-viscous[1])
    power=velocity[1]*viscous[1]+velocity[0]*viscous[0]
    capacity=effective_load*static_coefficient
    capacity=capacity*capacity  #98bef5/98bf11: product first, then square.
    residual=capacity-(force[1]*force[1]+force[0]*force[0])
    if not all(math.isfinite(v) for v in (*force,power,capacity,residual)):raise ValueError('Nonfinite trial arithmetic')
    if residual<=0:
        return BristleTrial('slide_transition',displacement,force,power,capacity,residual,None,None,2,
                            'Native kinetic branch immediately recomputes force and anchor; neither is implemented here.')
    world=tuple(normal_load*n[i]+t0[i]*force[0]+t1[i]*force[1] for i in range(3))
    arm=tuple(a-c for a,c in zip(anchor,center))
    torque=(world[2]*arm[1]-world[1]*arm[2],world[0]*arm[2]-arm[0]*world[2],arm[0]*world[1]-world[0]*arm[1])
    return BristleTrial('stick',displacement,force,power,capacity,residual,world,torque,1,
                        'Anchor unchanged; prepared trial only, no thermal integration or contact-state orchestration.')
