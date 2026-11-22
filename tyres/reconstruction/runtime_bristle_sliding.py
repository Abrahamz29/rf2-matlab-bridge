"""Prepared kinetic continuation of native ModMode140989870.

RSQRTSS is an injected hardware primitive, never approximated with1/sqrt.
Micro-deformation/friction/load preprocessing remains explicit caller input.
"""
from dataclasses import dataclass
import math
import struct


def _f32(value):
    return struct.unpack('<f',struct.pack('<f',value))[0]


@dataclass(frozen=True)
class PreparedLoadUpdate:
    target: float
    halfway_history: float
    updated_history: float
    stored_history_float32: float
    effective_load: float


def transition_load(*,current_history,stored_history,material_input,material_slope,
                    material_intercept,adhesion_scale,relaxation,normal_load):
    """Shared prepared1→2/2→1 micro-history update; h has no guessed units.

    Supply kinetic mat1d0/1c8 or static mat1c0/1b8 parameters, respectively.
    Native stores the updated history as float32 but uses binary64 for load.
    """
    values=(current_history,stored_history,material_input,material_slope,material_intercept,adhesion_scale,relaxation,normal_load)
    if not all(map(math.isfinite,values)):raise ValueError('Finite history/prepared material inputs required')
    target=(material_input*material_slope+material_intercept)*adhesion_scale
    halfway=current_history+(_f32(stored_history)-current_history)*.5
    updated=halfway+(target-halfway)*(relaxation*.5)
    return PreparedLoadUpdate(target,halfway,updated,_f32(updated),max(0.,normal_load-updated))


@dataclass(frozen=True)
class SlidingResult:
    next_state: int
    anchor: tuple
    history_velocity: tuple
    tangent_force: tuple
    world_force: tuple
    world_torque: tuple
    sliding_power_unscaled: float
    speed_squared_float32: float
    rsqrt_float32: float
    direction_dot: float | None
    restick_clamped: bool


def sliding_continuation(*,entry_state,contact_point,ring_center,tangent0,normal,tangent1,
                         tangent_velocity,history_velocity,inverse_spring,spring,damping,
                         effective_load,normal_load,kinetic_coefficient,static_coefficient,
                         rsqrtss,restick_effective_load=None):
    """entry_state2 continues sliding; entry_state1 means failed sticking trial.

    For entry1 caller must first confirm static residual<=0 and supply the NEW
    kinetic effective load after native micro-deformation update. For entry2
    a direction reversal requires restick_effective_load after its own native
    preprocessing. Coefficients, inverse springs and history are not guessed.
    rsqrtss accepts/returns an IEEE float32 represented as Python float and must
    execute the actual target primitive under the intended FP environment.
    """
    vectors=tuple(tuple(float(v) for v in row) for row in (contact_point,ring_center,tangent0,normal,tangent1))
    pairs=tuple(tuple(float(v) for v in row) for row in (tangent_velocity,history_velocity,inverse_spring,spring,damping))
    if entry_state not in (1,2):raise ValueError('Only state1 failed-trial or state2 continuation supported')
    if any(len(row)!=3 or not all(map(math.isfinite,row)) for row in vectors):raise ValueError('Finite world3 vectors required')
    if any(len(row)!=2 or not all(map(math.isfinite,row)) for row in pairs):raise ValueError('Finite tangent pairs required')
    if not all(map(math.isfinite,(effective_load,normal_load,kinetic_coefficient,static_coefficient))) or effective_load<0:
        raise ValueError('Finite coefficients and nonnegative prepared effective load required')
    point,center,t0,n,t1=vectors;velocity,history,inverse,stiffness,damper=pairs
    speed2=_f32((velocity[0]*velocity[0]+1.1754943508222875e-38)+velocity[1]*velocity[1])
    reciprocal=float(rsqrtss(speed2))
    if not math.isfinite(reciprocal) or reciprocal<=0 or _f32(reciprocal)!=reciprocal:
        raise ValueError('RSQRTSS backend must return a positive finite exact float32 result')
    # Float32 sign flip followed by CVTSS2SD precedes binary64 products.
    scale=(-reciprocal*kinetic_coefficient)*effective_load
    forces=(velocity[0]*scale,velocity[1]*scale)
    def make_anchor(f):
        u0=f[0]*inverse[0];u1=f[1]*inverse[1]
        return tuple(t0[i]*u0+n[i]*0.+t1[i]*u1+point[i] for i in range(3))
    anchor=make_anchor(forces);dot=None;clamped=False;power=0.;next_state=2
    next_history=velocity if entry_state==1 else history
    if entry_state==2:
        dot=velocity[1]*history[1]+velocity[0]*history[0]
        if dot>0:
            next_history=velocity
            power=-(velocity[1]*forces[1]+velocity[0]*forces[0])
        else:
            if restick_effective_load is None or not math.isfinite(restick_effective_load) or restick_effective_load<0:
                raise ValueError('Direction reversal requires explicit nonnegative prepared re-stick effective load')
            next_state=1
            displacement=(forces[0]*inverse[0],forces[1]*inverse[1])
            forces=(displacement[0]*stiffness[0]-velocity[0]*damper[0],
                    displacement[1]*stiffness[1]-velocity[1]*damper[1])
            cap=restick_effective_load*static_coefficient
            force2=forces[1]*forces[1]+forces[0]*forces[0]
            if cap*cap<force2:
                factor=cap/math.sqrt(force2)
                forces=(forces[0]*factor,forces[1]*factor)
                anchor=make_anchor(forces);clamped=True
            # Native leaves the first kinetic anchor unchanged if no clamp.
    world=tuple(normal_load*n[i]+t0[i]*forces[0]+t1[i]*forces[1] for i in range(3))
    arm=tuple(a-c for a,c in zip(anchor,center))
    torque=(world[2]*arm[1]-world[1]*arm[2],world[0]*arm[2]-world[2]*arm[0],world[1]*arm[0]-world[0]*arm[1])
    if not all(math.isfinite(v) for v in (*anchor,*forces,*world,*torque,power)):raise ValueError('Nonfinite kinetic arithmetic')
    return SlidingResult(next_state,anchor,next_history,forces,world,torque,power,speed2,reciprocal,dot,clamped)
