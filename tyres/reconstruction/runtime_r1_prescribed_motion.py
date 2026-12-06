"""Bounded fixed-height R1 motion with explicit world lateral speed and camber.

Static tTool setters establish Vx=LatVel, Vz=-LongVel and Camber in degrees
forming Rz(+camber). The spin is about that tilted first column. No vertical
load/free-rolling controller or nonzero-control native parity is implied.
"""
from dataclasses import replace
import math

from .runtime_ring_initial_state import initial_ring_state

def _camber_radians(degrees):
    # Native 7e1ab0 multiplies pi, then 1/180 (not a single rounded constant).
    return (degrees*3.141592653589793)*0.005555555555555556

def apply_prescribed_initial_controls(state, scenario):
    """Reorient initial ring/inertia and set translation without advancing time."""
    lateral,camber = scenario.lateral_velocity_m_s,scenario.camber_deg
    if lateral == 0. and camber == 0.:
        return state
    velocity = (lateral,0.,-scenario.longitudinal_velocity_m_s)
    if camber == 0.:
        return replace(state,velocity=velocity)
    angle = _camber_radians(camber)
    s,c = math.sin(angle),math.cos(angle)
    orientation = (c,-s,0.,s,c,-0.,0.,0.,1.)
    spin = -(scenario.longitudinal_velocity_m_s*(1.+scenario.slip_ratio))/scenario.nominal_radius_m
    angular_velocity = (spin*c,spin*s,spin*0.)
    prepared = initial_ring_state(mass=1./state.inverse_mass,
        principal_inertia=state.principal_inertia,position=state.position,velocity=velocity,
        orientation=orientation,angular_velocity=angular_velocity,rotation_counter=state.rotation_counter)
    # The original TGM-derived inverse mass is authoritative; avoid changing
    # it through an unnecessary reciprocal round trip during reorientation.
    return replace(prepared,inverse_mass=state.inverse_mass)

def prescribed_hub_motion(scene, step, dt):
    """Analytic fixed-height translation and spin Rz(camber)*Rx(spin*t).

Step 1 uses t=0; step N uses (N-1)*dt, matching the existing source driver.
Zero camber calls the established implementation verbatim, including signed
zeros and its original trig/operation order. Lateral translation is already
carried by hub_initial.velocity and works through that same zero-camber path.
"""
    if type(step) is not int or step < 1:
        raise ValueError('Positive prescribed hub step required')
    if dt != scene.force.dt or not math.isfinite(dt) or dt <= 0.:
        raise ValueError('Use the initialized positive runtime timestep')
    if scene.scenario.camber_deg == 0.:
        from runtime_r1_engine import straight_hub_motion
        return straight_hub_motion(scene,step,dt)
    hub = scene.hub_initial
    time = (step-1)*dt
    gamma = _camber_radians(scene.scenario.camber_deg)
    sg,cg = math.sin(gamma),math.cos(gamma)
    spin = -(scene.scenario.longitudinal_velocity_m_s*(1.+scene.scenario.slip_ratio))/scene.scenario.nominal_radius_m
    angle = spin*time
    s,c = math.sin(angle),math.cos(angle)
    orientation = (cg,-sg*c,sg*s,
                   sg,cg*c,-cg*s,
                   0.,s,c)
    return replace(hub,orientation=orientation,
                   position=tuple(hub.position[i]+hub.velocity[i]*time for i in range(3)))
