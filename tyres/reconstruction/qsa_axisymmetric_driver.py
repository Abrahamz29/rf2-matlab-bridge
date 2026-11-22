"""Bounded axisymmetric integration with active/full-count completion metric."""
from dataclasses import dataclass,asdict
import math
from .qsa_axisymmetric import axisymmetric_step
from .qsa_convergence import completion_metric

@dataclass(frozen=True)
class AxisymmetricRun:
    state: object
    plane_magnitudes: tuple
    trace: tuple
    stop_reason: str

def run_axisymmetric(state,*,assembly_inputs,gas,plane_magnitudes,max_steps,step_factor,time_scale,
        auto_damping=False,goal_load=0.,stop_on_convergence=True,on_trace=None,noncontact_only=False,
        checkpoint_every=0,on_checkpoint=None):
    if type(max_steps) is not int or max_steps<0:raise ValueError('Nonnegative integer step limit required')
    if type(checkpoint_every) is not int or checkpoint_every<0:raise ValueError('Nonnegative checkpoint interval required')
    n=len(assembly_inputs['outer_geometry'])*assembly_inputs['layers'];total=0.
    for m in state.masses:total+=m
    trace=[];elapsed=0.
    def observe(iteration,result=None):
        metric=completion_metric(state.forces[:n],total_mass=total,full_state_count=len(state.positions),
            section_count=assembly_inputs['sections'],axisymmetric=True)
        for arrays in (state.positions,state.velocities,state.forces):
            if any(not all(map(math.isfinite,row)) for row in arrays):raise ValueError('Nonfinite integration state')
        row=dict(iteration=iteration,simulation_time_s=elapsed,metric=asdict(metric),
            step_counter=state.step_counter,damping=state.damping,ramp=state.ramp,
            maximum_active_speed=max(math.sqrt(sum(x*x for x in v)) for v in state.velocities[:n]),
            contact_load=sum(plane_magnitudes),pressure_pa=None if result is None else result.pressure_pa,
            refresh_rotations=None if result is None else result.refresh_rotations)
        trace.append(row)
        if on_trace:on_trace(row)
        return metric.complete
    complete=observe(0)
    for iteration in range(1,max_steps+1):
        if complete and stop_on_convergence:break
        if noncontact_only:
            from .qsa_relaxation_driver import require_noncontact
            require_noncontact(state,assembly_inputs)
        result=axisymmetric_step(state,assembly_inputs=assembly_inputs,gas=gas,
            previous_plane_magnitudes=plane_magnitudes,step_factor=step_factor,time_scale=time_scale,
            auto_damping=auto_damping,goal_load=goal_load,capture_stages=False)
        state=result.state;plane_magnitudes=result.assembly.plane_magnitudes;elapsed+=result.effective_dt
        complete=observe(iteration,result)
        if on_checkpoint and checkpoint_every and iteration%checkpoint_every==0:
            on_checkpoint(iteration,state,plane_magnitudes)
    return AxisymmetricRun(state,plane_magnitudes,tuple(trace),'native_metric' if complete and stop_on_convergence else 'step_limit')
