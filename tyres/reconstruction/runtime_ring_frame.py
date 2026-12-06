"""Prepared 9ac770 tail: sector mass-center correction and rigid integration.

Source: ASM 1409acd39..1409ad080. This caller wrapper has analytic validation;
only its nested impulse/drift primitives have native phase comparisons.
"""
from dataclasses import dataclass, replace
import math
from runtime_rigid_ring import RigidRingState, _validate, impulse_step, drift_step


@dataclass(frozen=True)
class RingFrameResult:
    state: RigidRingState
    force: tuple
    torque: tuple
    local_mass_offset: tuple | None
    old_world_offset: tuple | None
    new_world_offset: tuple | None


def _world(o, local):
    x,y,z=local
    return tuple((y*o[r*3+1]+x*o[r*3])+z*o[r*3+2] for r in range(3))


def ring_frame_step(state,dt,force,torque,*,enabled,mass,sector_first_moments,
                    external_acceleration,sin=math.sin,cos=math.cos,integrate=None):
    """Finish caller after coupling. Sector inputs are eight (20,28,30) triples.

Mass is runtime e18, independent of supplied inverse_mass (runtime e68).
The disabled native branch leaves force, torque and state unchanged.
"""
    _validate(state)
    if not enabled:return RingFrameResult(state,tuple(force),tuple(torque),None,None,None)
    if len(sector_first_moments)!=8 or any(len(v)!=3 for v in sector_first_moments):
        raise ValueError('Eight sector first-moment triples required')
    if any(len(v)!=3 for v in (force,torque,external_acceleration)):
        raise ValueError('Three-component force, torque and acceleration required')
    if not all(map(math.isfinite,(dt,mass,*force,*torque,*external_acceleration,
                                 *(x for row in sector_first_moments for x in row)))):
        raise ValueError('Finite frame inputs required')
    # X starts with sign-bit negation; Y/Z start with subtraction from +0.
    offsets=[]
    for axis in range(3):
        total=-sector_first_moments[0][axis] if axis==0 else 0.-sector_first_moments[0][axis]
        for row in sector_first_moments[1:]:total=total-row[axis]
        offsets.append(total*state.inverse_mass)
    local=tuple(offsets);old=_world(state.orientation,local)
    x,y,z=old;fx,fy,fz=force
    corrected_torque=(torque[0]-(y*fz-z*fy),torque[1]-(z*fx-x*fz),torque[2]-(x*fy-y*fx))
    corrected_force=tuple(mass*a+f for a,f in zip(external_acceleration,force))
    moved=(drift_step(impulse_step(state,dt,corrected_force,corrected_torque),dt,sin=sin,cos=cos)
           if integrate is None else integrate(state,dt,corrected_force,corrected_torque))
    new=_world(moved.orientation,local)
    moved=replace(moved,position=tuple((a-b)+p for a,b,p in zip(old,new,moved.position)))
    _validate(moved)
    return RingFrameResult(moved,corrected_force,corrected_torque,local,old,new)
