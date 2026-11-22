"""Bounded prepared-state driver; explicit observation timing, no equilibrium claim."""
from dataclasses import dataclass,replace
import math
from .qsa_step import nonaxisymmetric_step
from .qsa_force_assembly import assemble_forces
from .qsa_air_volume import air_volume
from .qsa_convergence import completion_metric


@dataclass(frozen=True)
class RelaxationRun:
    state: object
    trace: tuple
    stop_reason: str
    converged: bool
    simulated_time_s: float
    observation_mode: str


def require_noncontact(state,inputs):
    normal=inputs['plane_normal']
    if any(state.plane_offset-((p[1]*normal[1]+p[0]*normal[0])+p[2]*normal[2])>0 for p in state.positions):
        raise ValueError('State entered contact without prepared plane stiffness')


def refresh_observation(state,*,assembly_inputs,gas):
    """9a44c0 optional recompute: current gas volume, no rotation refresh or drift.

    Writes current forces/feedback back into state, affecting next-step history.
    """
    pressure=gas.pressure_pa
    if not gas.fixed_pressure:
        volume=air_volume(state.positions,[g[0] for g in assembly_inputs['inner_geometry']],
                          section_count=assembly_inputs['sections'],layer_count=assembly_inputs['layers'],rim_volume=gas.rim_volume).volume
        if not math.isfinite(volume) or volume<=0:raise ValueError('Positive finite observation gas volume required')
        pressure=(gas.moles*8.31447215*gas.temperature_k)/volume
    assembly=assemble_forces(state.positions,state.velocities,state.masses,bulk_groups=state.bulk_groups,
        plane_offset=state.plane_offset,patch_force=state.patch_force,width_parameter=state.width_parameter,
        inner_pressure=pressure,refresh_rotations=False,capture_stages=False,**assembly_inputs)
    state=replace(state,forces=assembly.forces,bulk_groups=assembly.bulk_groups,
                  patch_force=assembly.feedback.patch_force,width_parameter=assembly.feedback.width_parameter)
    return state,pressure,assembly.plane_magnitudes


def run_relaxation(state,*,assembly_inputs,gas,max_steps,step_factor,time_scale,auto_damping=False,
                   goal_load=0.,observation_mode='integration',stop_on_convergence=True,
                   checkpoint_every=0,on_checkpoint=None,on_trace=None,noncontact_only=False):
    """Reuse masses/coefficients/reference records; update rotations on native cadence.

    integration observes forces used before drift; recompute models the optional
    UI getter after drift and carries its force history into the next step.
    Callbacks receive completed states only. A bounded run need not converge.
    """
    if not isinstance(max_steps,int) or max_steps<0:raise ValueError('Nonnegative integer step bound required')
    if observation_mode not in ('integration','recompute'):raise ValueError('Explicit integration or recompute observation mode required')
    if not isinstance(checkpoint_every,int) or checkpoint_every<0:raise ValueError('Nonnegative checkpoint cadence required')
    total_mass=0.
    for mass in state.masses:total_mass=total_mass+mass
    trace=[];elapsed=0.;reason='step_limit';complete=False
    for iteration in range(1,max_steps+1):
        if noncontact_only:require_noncontact(state,assembly_inputs)
        before=state
        result=nonaxisymmetric_step(state,assembly_inputs=assembly_inputs,gas=gas,step_factor=step_factor,
             time_scale=time_scale,auto_damping=auto_damping,goal_load=goal_load,capture_stages=False)
        state=result.state;pressure=result.pressure_pa;contact=result.measured_contact_load
        if noncontact_only:require_noncontact(state,assembly_inputs)
        if observation_mode=='recompute':
            state,pressure,contact_values=refresh_observation(state,assembly_inputs=assembly_inputs,gas=gas)
            contact=0.
            for value in contact_values:contact=contact+value
        metric=completion_metric(state.forces,total_mass=total_mass,full_state_count=len(state.positions))
        speed=max(math.sqrt(sum(x*x for x in row)) for row in state.velocities)
        displacement=max(math.sqrt(sum((x-y)**2 for x,y in zip(a,b))) for a,b in zip(state.positions,before.positions))
        if not math.isfinite(speed) or not math.isfinite(displacement):raise ValueError('Nonfinite trajectory result')
        elapsed=elapsed+result.effective_dt
        row=dict(iteration=iteration,native_step_counter=state.step_counter,effective_dt_s=result.effective_dt,
                 simulated_time_s=elapsed,ramp=state.ramp,damping=state.damping,rotation_refreshed=result.refresh_rotations,
                 pressure_pa=pressure,contact_load_n=contact,plane_offset=state.plane_offset,max_speed_m_s=speed,
                 max_step_displacement_m=displacement,maximum_force_n=metric.maximum_force_norm,
                 mean_force_norm_n=metric.mean_force_norm,combined_error_n=metric.combined_error,
                 convergence_threshold_n=metric.threshold,progress_percent=metric.progress_percent,complete=metric.complete)
        trace.append(row)
        complete=metric.complete
        if on_trace is not None:on_trace(row)
        if checkpoint_every and iteration%checkpoint_every==0 and on_checkpoint is not None:on_checkpoint(iteration,state,row)
        if stop_on_convergence and metric.complete:reason='native_completion_metric';complete=True;break
    return RelaxationRun(state,tuple(trace),reason,complete,elapsed,observation_mode)
