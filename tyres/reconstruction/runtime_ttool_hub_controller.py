"""Bounded tTool realtime hub load/free-rolling controller, not QSA control.

Source: 1407dc350 at 7dcfeb..7dd239 and constructor 1407e6fd0.
Only the rigid-ring-enabled path is admitted. No native active-control parity
claim follows from the static reconstruction. Caller supplies post-coupling
HUB reaction forces and torques, not raw contact force or ring force.
"""
from dataclasses import dataclass
import math
from .runtime_rigid_ring import RigidRingState, _validate, impulse_step, drift_step
from .runtime_ring_initial_state import initial_ring_state
from .runtime_ring_coupling import CoupledBody

HUB_MASS_KG=11.5
HUB_INVERSE_MASS=0.08695652173913043
HUB_PRINCIPAL_INERTIA=(0.45,0.35,0.35)
FIXED_DT=1./2400.

@dataclass(frozen=True)
class HubControllerStep:
    state: RigidRingState
    measured_hub_force: tuple
    measured_hub_torque: tuple
    applied_force: tuple
    applied_torque: tuple
    axle_torque: float
    target_load_active: bool
    free_rolling_active: bool

def initial_hub_state(motion,*,rotation_counter):
    """Use native hub constants and explicit pose/repair phase.

The constructor seeds body+0xd8 from 14054ce08; that phase is not inferred
from a TGM. For a native comparison supply the observed initial phase. A
chosen source-only phase must be labelled as such by the caller.
"""
    return initial_ring_state(mass=HUB_MASS_KG,principal_inertia=HUB_PRINCIPAL_INERTIA,
        position=motion.position,velocity=motion.velocity,orientation=motion.orientation,
        angular_velocity=motion.angular_velocity,rotation_counter=rotation_counter)

def coupled_hub_input(state):
    """Kinematic input to the next tyre step with cleared force accumulators."""
    _validate(state)
    return CoupledBody(state.position,state.velocity,state.orientation,state.angular_velocity,
                       (0.,0.,0.),(0.,0.,0.))

def advance_hub_controller(state,*,reaction_force,reaction_torque,goal_load_n=-1.,
                           free_rolling=False,rigid_ring_enabled=True,dt=FIXED_DT):
    """Select hub loads after tyre coupling, then native kick and drift.

Bounded admission: 2400 Hz, native hub mass/inertia, goal -1..20000 N.
The bound is this source helper's admitted research domain, not a native cap.
Native activation is strictly goal > 0. No velocity reset, settling shortcut,
height correction or zero-slip constraint is imposed. Nonpositive goal removes
the vertical driving force; an already moving hub continues its motion.
"""
    _validate(state)
    if type(free_rolling) is not bool or type(rigid_ring_enabled) is not bool:
        raise ValueError('Explicit free-rolling/rigid-ring booleans required')
    if not rigid_ring_enabled:
        raise ValueError('Only the rigid-ring-enabled tTool hub path is reconstructed here')
    if not math.isfinite(dt) or dt!=FIXED_DT:
        raise ValueError('Bounded tTool hub helper requires 2400 Hz')
    if not math.isfinite(goal_load_n) or not -1.<=goal_load_n<=20000.:
        raise ValueError('Finite admitted goal load -1..20000 N required')
    force,torque=tuple(reaction_force),tuple(reaction_torque)
    if len(force)!=3 or len(torque)!=3 or not all(math.isfinite(v) for v in (*force,*torque)):
        raise ValueError('Finite three-component post-coupling hub reactions required')
    if state.inverse_mass!=HUB_INVERSE_MASS or state.principal_inertia!=HUB_PRINCIPAL_INERTIA:
        raise ValueError('Explicit native tTool hub mass and inertia required')
    applied_force=(0.,0.,0.);applied_torque=(0.,0.,0.);axle_torque=0.
    if free_rolling:
        o=state.orientation;ax,ay,az=o[0],o[3],o[6]
        # 7dd09c..7dd0d8: y product plus x product, then z; add cleared +0.
        axle_torque=(ay*torque[1]+ax*torque[0])+az*torque[2]
        applied_torque=(ax*axle_torque+0.,ay*axle_torque+0.,az*axle_torque+0.)
    active=goal_load_n>0.
    if active: applied_force=(0.,(force[1]-goal_load_n)+0.,0.)
    kicked=impulse_step(state,dt,applied_force,applied_torque)
    advanced=drift_step(kicked,dt)
    return HubControllerStep(advanced,force,torque,applied_force,applied_torque,axle_torque,active,free_rolling)
