"""Evidence-backed structural Auto-QSA controls and call-sized stepping.

99f260 only. Explicit global adaptive history and rounding mode are required;
this module does not silently promote an unconverged state to a lookup record.
"""
from dataclasses import dataclass,replace
import math
from .qsa_convergence import completion_metric
from .qsa_axisymmetric import axisymmetric_step
from .qsa_step import nonaxisymmetric_step

@dataclass(frozen=True)
class AdaptiveHistory:
    counter: int
    previous_mean: float
    previous_previous_mean: float
    reference_mean: float
    stagnant_samples: int

@dataclass(frozen=True)
class AdaptiveObservation:
    history: AdaptiveHistory
    ramp: float
    sampled: bool
    mean_force: float | None
    divergence_reset: bool
    stagnation_limit: int | None
    stagnation_cap: bool

def adaptive_update(history,*,mean_force,ramp,user_dt_multiplier,round_to_int):
    """99f260 increments globalcounter; samples every4 integration steps.

    round_to_int models CVTSD2SI/MXCSR. Supply round for default nearest-even;
    caller must establish that rounding policy, not infer it from pseudocode.
    """
    if type(history.counter) is not int or not 0<=history.counter<=0xffffffff:raise ValueError('uint32 globalcounter required')
    if type(history.stagnant_samples) is not int or not 0<=history.stagnant_samples<=0xffffffff:raise ValueError('uint32 stagnationcount required')
    if not all(map(math.isfinite,(mean_force,ramp,user_dt_multiplier,history.previous_mean,history.previous_previous_mean,history.reference_mean))):raise ValueError('Finite adaptive state required')
    counter=(history.counter+1)&0xffffffff
    if counter&3:return AdaptiveObservation(replace(history,counter=counter),ramp,False,None,False,None,False)
    reset=mean_force>1000. and history.previous_mean<mean_force and history.previous_previous_mean<history.previous_mean
    if reset:ramp=.5
    ratio=None if history.reference_mean<=0 else mean_force/history.reference_mean
    samples=history.stagnant_samples;reference=history.reference_mean;limit=None;cap=False
    if ratio is None or ratio<=.995 or 1.005<=ratio:samples=0;reference=mean_force
    else:
        samples=(samples+1)&0xffffffff
        rounded=round_to_int(max(0.,1.-user_dt_multiplier)*1000.)
        if type(rounded) is not int or not -(1<<31)<=rounded<(1<<31):raise ValueError('Explicit signed32 CVTSD2SI result required')
        limit=(rounded+25)&0xffffffff
        if limit<=samples:ramp=min(ramp,.75);cap=True
    return AdaptiveObservation(AdaptiveHistory(counter,mean_force,history.previous_mean,reference,samples),ramp,True,mean_force,reset,limit,cap)

def structural_settings(base,*,test_index,total_mass,gauge_pressure,temperature,rotation_squared):
    """99f260 init controls; retained fields (including ramp/damping) stay explicit."""
    if test_index not in range(5):raise ValueError('Structural test index0..4 required')
    if total_mass<=0 or rotation_squared<0 or not all(map(math.isfinite,(total_mass,gauge_pressure,temperature,rotation_squared))):raise ValueError('Valid condition/mass required')
    out=dict(base);force=[0.,0.,0.];torque=[0.,0.,0.]
    if test_index==1:force[0]=total_mass*40.
    if test_index==2:torque[0]=total_mass*12.5
    if test_index==3:force[1]=total_mass*40.
    if test_index==4:torque[1]=total_mass*12.5
    out.update(step_counter=0xffffffff,auto_damping=True,outer_pressure_pa=101325.,
        carcass_temperature_k=temperature,angular_speed_rad_s=math.sqrt(rotation_squared),
        plane_normal=[0.,1.,0.],plane_offset=-2.,target_x=0.,target_z=0.,width_parameter=-1.,
        patch_force=[0.,0.],selected_force=force,selected_torque=torque,reference_geometry=False,
        gas={**base['gas'],'fixed_pressure':True,'pressure_pa':gauge_pressure+101325.})
    return out,test_index<3

def prepare_structural_test(model,settings,*,axisymmetric):
    """Fresh source initialization for EVERY structural test; no geometry cache."""
    from .qsa_source_state import prepare_source_state
    prepared=prepare_source_state(model,settings,axisymmetric=axisymmetric)
    zeros=((0.,0.,0.),)*len(prepared.state.positions)
    state=replace(prepared.state,forces=zeros,velocities=zeros,step_counter=0xffffffff,
        patch_force=tuple(settings['patch_force']),width_parameter=settings['width_parameter'])
    return replace(prepared,state=state,plane_magnitudes=(0.,)*len(zeros))

@dataclass(frozen=True)
class AutomatedBlock:
    state: object
    plane_magnitudes: tuple
    adaptive_history: AdaptiveHistory
    observations: tuple
    completion: object

def run_structural_block(state,*,assembly_inputs,gas,axisymmetric,plane_magnitudes,
        adaptive_history,round_to_int,step_factor,time_scale,goal_load=0.,reuse_validated_buffers=True,reuse_bulk_topology=True):
    """Exactly1000axisym/100full steps, then one no-recompute completion check.

    Call only for the currently initialized structural case. Caller controls
    advancement to the next fresh test and result observation after completion.
    """
    total=0.
    for mass in state.masses:total+=mass
    active=len(state.positions)//assembly_inputs['sections'] if axisymmetric else len(state.positions)
    reusable=(type(state.masses) is tuple and all(type(x) is float for x in state.masses)
        and all(type(values) is tuple and all(type(row) is tuple and len(row)==3 and all(type(x) is float for x in row) for row in values)
                for values in (state.positions,state.velocities,state.forces)))
    def validate_dynamic():
        for values in (state.positions,state.velocities,state.forces):
            if len(values)!=len(state.masses) or any(len(row)!=3 or not all(map(math.isfinite,row)) for row in values):
                raise ValueError('Invalid or nonfinite Auto-QSA dynamic state')
        if len(plane_magnitudes)!=len(state.masses) or not all(map(math.isfinite,plane_magnitudes)):
            raise ValueError('Invalid Auto-QSA contact state')
    validate_dynamic()
    bulk_topology=None
    if axisymmetric and reuse_bulk_topology and all(type(cell.nodes) is tuple for group in state.bulk_groups for cell in group):
        from .qsa_bulk_topology import AxisymmetricBulkTopology
        bulk_topology=AxisymmetricBulkTopology.prepare(state.bulk_groups,len(state.positions))
    observations=[]
    for iteration in range(1000 if axisymmetric else 100):
        step=axisymmetric_step if axisymmetric else nonaxisymmetric_step
        extra={'previous_plane_magnitudes':plane_magnitudes} if axisymmetric else {}
        if axisymmetric:extra['_validated']=bool(reuse_validated_buffers and reusable and iteration>0)
        result=step(state,assembly_inputs=assembly_inputs if bulk_topology is None else {**assembly_inputs,'bulk_topology':bulk_topology},gas=gas,step_factor=step_factor,time_scale=time_scale,
            auto_damping=True,goal_load=goal_load,capture_stages=False,**extra)
        state=result.state;plane_magnitudes=result.assembly.plane_magnitudes
        validate_dynamic()
        metric=completion_metric(state.forces[:active],total_mass=total,full_state_count=len(state.positions),
            section_count=assembly_inputs['sections'],axisymmetric=axisymmetric)
        observation=adaptive_update(adaptive_history,mean_force=metric.mean_force_norm,ramp=state.ramp,
            user_dt_multiplier=step_factor,round_to_int=round_to_int)
        adaptive_history=observation.history;state=replace(state,ramp=observation.ramp)
        observations.append(observation)
    return AutomatedBlock(state,plane_magnitudes,adaptive_history,tuple(observations),metric)
