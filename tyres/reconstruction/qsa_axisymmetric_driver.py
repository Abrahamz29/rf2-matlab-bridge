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
        checkpoint_every=0,on_checkpoint=None,reuse_validated_buffers=True,reuse_bulk_topology=True):
    if type(max_steps) is not int or max_steps<0:raise ValueError('Nonnegative integer step limit required')
    if type(checkpoint_every) is not int or checkpoint_every<0:raise ValueError('Nonnegative checkpoint interval required')
    n=len(assembly_inputs['outer_geometry'])*assembly_inputs['layers'];total=0.
    # A full validated first step admits dimensions/masses/static coefficients.
    # Only immutable float buffers can subsequently bypass repeated conversion.
    reusable=(type(state.masses) is tuple and all(type(x) is float for x in state.masses))
    def immutable_vectors(values):
        return type(values) is tuple and all(type(row) is tuple and len(row)==3 and all(type(x) is float for x in row) for row in values)
    reusable=reusable and all(immutable_vectors(values) for values in (state.positions,state.velocities,state.forces))
    for m in state.masses:total+=m
    bulk_topology=None
    if reuse_bulk_topology and all(type(cell.nodes) is tuple for group in state.bulk_groups for cell in group):
        from .qsa_bulk_topology import AxisymmetricBulkTopology
        bulk_topology=AxisymmetricBulkTopology.prepare(state.bulk_groups,len(state.positions))
    trace=[];elapsed=0.
    def observe(iteration,result=None):
        metric=completion_metric(state.forces[:n],total_mass=total,full_state_count=len(state.positions),
            section_count=assembly_inputs['sections'],axisymmetric=True)
        for arrays in (state.positions,state.velocities,state.forces):
            if len(arrays)!=len(state.masses) or any(len(row)!=3 or not all(map(math.isfinite,row)) for row in arrays):raise ValueError('Invalid or nonfinite integration state')
        if len(plane_magnitudes)!=len(state.masses) or not all(map(math.isfinite,plane_magnitudes)):
            raise ValueError('Invalid or nonfinite contact state')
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
        result=axisymmetric_step(state,assembly_inputs=assembly_inputs if bulk_topology is None else {**assembly_inputs,'bulk_topology':bulk_topology},gas=gas,
            previous_plane_magnitudes=plane_magnitudes,step_factor=step_factor,time_scale=time_scale,
            auto_damping=auto_damping,goal_load=goal_load,capture_stages=False,
            _validated=bool(reuse_validated_buffers and reusable and iteration>1))
        state=result.state;plane_magnitudes=result.assembly.plane_magnitudes;elapsed+=result.effective_dt
        complete=observe(iteration,result)
        if on_checkpoint and checkpoint_every and iteration%checkpoint_every==0:
            on_checkpoint(iteration,state,plane_magnitudes)
    return AxisymmetricRun(state,plane_magnitudes,tuple(trace),'native_metric' if complete and stop_on_convergence else 'step_limit')
