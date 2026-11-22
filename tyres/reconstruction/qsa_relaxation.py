"""Partial QSA relaxation arithmetic from Dedicated 0x1404ef5d0/1404f0140.

Forces/masses must be supplied. No structural force assembly, contact, constraints,
complete solver scheduling or gas-pressure coupling is implemented. Separate
helpers below implement axisymmetric neighbor rotation and plane load control.
"""
from dataclasses import dataclass
import math


def _vectors(values,name):
    result=tuple(tuple(float(x) for x in row) for row in values)
    if any(len(row)!=3 or not all(math.isfinite(x) for x in row) for row in result):
        raise ValueError(name+' must contain finite 3-vectors')
    return result


def _norm(row):
    return math.sqrt(row[0]*row[0]+row[1]*row[1]+row[2]*row[2])


@dataclass(frozen=True)
class RelaxationResult:
    positions: tuple
    velocities: tuple
    previous_forces_for_next_step: tuple
    ramp: float
    effective_dt: float
    damping: float


def relaxation_step(positions,velocities,previous_forces,forces,masses,*,
                    step_factor,time_scale,ramp,damping=1.0,auto_damping=False,
                    axisymmetric=False,damping_velocities=None,_validated_damping=False):
    """Advance caller-selected active nodes using supplied newly assembled forces.

    Native dt order: (state[+0x10]*state[+8])*updated_ramp.
    Previous forces are those copied before force assembly; returned current
    forces become previous forces for the next call. Auto-damping samples every
    native node, including inactive neighbors: supply damping_velocities when
    positions contains only an axisymmetric active subset.
    """
    positions=_vectors(positions,'positions');velocities=_vectors(velocities,'velocities')
    previous_forces=_vectors(previous_forces,'previous_forces');forces=_vectors(forces,'forces')
    masses=tuple(float(m) for m in masses)
    if len({len(positions),len(velocities),len(previous_forces),len(forces),len(masses)})!=1:
        raise ValueError('Node counts differ')
    if any(not math.isfinite(m) or m<=0 for m in masses):raise ValueError('Mass must be finite and positive')
    if not all(math.isfinite(x) for x in [step_factor,time_scale,ramp,damping]):raise ValueError('Nonfinite step parameter')
    if step_factor<0 or time_scale<0 or not 0<=ramp<=1:raise ValueError('Invalid timestep/ramp')
    new_ramp=min(ramp+0.0002,1.0)
    if auto_damping:
        samples=velocities if damping_velocities is None else (damping_velocities if _validated_damping else _vectors(damping_velocities,'damping_velocities'))
        maximum_squared=0.0
        for row in samples:
            squared=row[0]*row[0]+row[1]*row[1]+row[2]*row[2]
            maximum_squared=max(maximum_squared,squared)
        maximum_speed=math.sqrt(maximum_squared)
        damping=max(.99,(.9995-maximum_speed*.01) if axisymmetric else (.9994-maximum_speed*.001))
    dt=(step_factor*time_scale)*new_ramp
    new_positions=[];new_velocities=[]
    for pos,vel,old_force,force,mass in zip(positions,velocities,previous_forces,forces,masses):
        factor=(1.0/mass)*dt
        updated=tuple(damping*v+(f+(f-old)*.1)*factor for v,f,old in zip(vel,force,old_force))
        new_velocities.append(updated)
        new_positions.append(tuple(dt*v+x for x,v in zip(pos,updated)))
    return RelaxationResult(tuple(new_positions),tuple(new_velocities),forces,new_ramp,dt,damping)


def force_residual(forces,*,axisymmetric=False,section_count=1):
    """0x1404f0140 sum of force norms, NOT RMS or maximum residual.

    Caller supplies active-sector forces only in axisymmetric mode. Native
    optional recomputation of forces is outside this arithmetic primitive.
    """
    if not isinstance(section_count,int) or section_count<1:raise ValueError('Invalid section_count')
    total=0.0
    for row in _vectors(forces,'forces'):
        total=total+_norm(row)
    return total*section_count if axisymmetric else total


def synchronize_axisymmetric_neighbors(positions,velocities,*,profile_count,layer_count,section_count,_validated=False):
    """4ef5d0 tail: rotate sector0 into sector1 and sectorN-1, not all sectors.

    Copy only positions/velocities; residual forces and history are unchanged.
    The active sector must already have completed its relaxation update.
    """
    p=list(positions if _validated else _vectors(positions,'positions'));v=list(velocities if _validated else _vectors(velocities,'velocities'))
    if any(not isinstance(x,int) or x<1 for x in (profile_count,layer_count,section_count)) or section_count<3:
        raise ValueError('Positive dimensions and at least three sections required offline')
    stride=profile_count*layer_count
    if len(p)!=stride*section_count or len(v)!=len(p):raise ValueError('Full state dimensions mismatch')
    angle=6.283185307179586/section_count;sine=math.sin(angle);cosine=math.cos(angle)
    for layer in range(layer_count):
        for node in range(profile_count):
            first=layer*profile_count+node;plus=stride+first;minus=(section_count-1)*stride+first
            for values in (p,v):
                x,y,z=values[first]
                values[plus]=(x,y*cosine-z*sine,y*sine+z*cosine)
                values[minus]=(x,y*cosine+z*sine,z*cosine-y*sine)
    return tuple(p),tuple(v)


def update_plane_load_control(plane_offset,goal_load,measured_contact_load):
    """4ef5d0 tail: explicit-Euler-like scalar feedback, no timestep multiplier."""
    if not all(math.isfinite(x) for x in (plane_offset,goal_load,measured_contact_load)):
        raise ValueError('Finite plane controller inputs required')
    if goal_load<=0:return plane_offset
    gain=3e-7 if measured_contact_load==0.0 else 3e-9
    return (goal_load-measured_contact_load)*gain+plane_offset
