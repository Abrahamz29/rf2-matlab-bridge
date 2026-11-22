"""Prepared per-bristle state dispatcher; no hidden load/friction producers."""
from dataclasses import dataclass
import math
import struct
try:
    from .runtime_bristle_activation import activate_bristle
    from .runtime_bristle_trial import sticking_trial
    from .runtime_bristle_sliding import sliding_continuation,PreparedLoadUpdate
except ImportError:
    from runtime_bristle_activation import activate_bristle
    from runtime_bristle_trial import sticking_trial
    from runtime_bristle_sliding import sliding_continuation,PreparedLoadUpdate


def _f32(value):return struct.unpack('<f',struct.pack('<f',value))[0]


@dataclass(frozen=True)
class BristleState:
    code: int
    anchor: tuple
    history_velocity: tuple
    micro_history_float32: float


@dataclass(frozen=True)
class BristleDispatch:
    state: BristleState
    branch: str
    world_force: tuple | None
    world_torque: tuple | None
    damping_power: float | None
    sliding_power_unscaled: float | None
    effective_load: float
    history_before_float32_store: float
    stages: tuple


def dispatch_bristle(state,*,common,prepared_history,effective_load,activation_parameters,
                     transition_provider,rsqrtss):
    """Compose existing proven branches, with explicit upstream preparation.

    common contains contact_point,ring_center,tangent0,normal,tangent1,
    tangent_velocity,spring,damping,inverse_spring,normal_load,
    static_coefficient,kinetic_coefficient. activation_parameters contains
    normal_velocity,penetration,dt and the five activation static-history inputs.
    Only the relevant branch accesses its inputs; unused branch dictionaries
    need not contain dummy values.

    prepared_history is the OLD-state-specific history update before the trial;
    effective_load is its later area-weighted load, explicitly supplied because
    intervening preprocessing is not inferred here. transition_provider is
    called ONLY for1→2 or2→1, with(from_state,to_state,current_history,
    stored_history,normal_load), and must return PreparedLoadUpdate. rsqrtss
    is likewise called only when kinetic evaluation is actually required.
    """
    if state.code not in (0,1,2):raise NotImplementedError('Only established native states0/1/2 supported')
    if len(state.anchor)!=3 or len(state.history_velocity)!=2 or not all(map(math.isfinite,(*state.anchor,*state.history_velocity,state.micro_history_float32,prepared_history,effective_load))):raise ValueError('Finite bristle state/prepared history/load required')
    if _f32(state.micro_history_float32)!=state.micro_history_float32:raise ValueError('Stored micro-history must be exact float32')
    force_keys=('contact_point','ring_center','tangent0','normal','tangent1','tangent_velocity','spring','damping','normal_load','static_coefficient')
    args={key:common[key] for key in force_keys}
    stages=[];history=prepared_history;load=effective_load
    def transition(target):
        update=transition_provider(from_state=state.code,to_state=target,current_history=history,
                                   stored_history=state.micro_history_float32,normal_load=common['normal_load'])
        if not isinstance(update,PreparedLoadUpdate):raise TypeError('Transition provider must return PreparedLoadUpdate')
        if not all(map(math.isfinite,(update.updated_history,update.stored_history_float32,update.effective_load))) or update.effective_load<0:raise ValueError('Invalid prepared transition update')
        if _f32(update.updated_history)!=update.stored_history_float32:raise ValueError('Transition history float32 store mismatch')
        stages.append(('transition_history',update));return update
    if state.code==0:
        result=activate_bristle(**args,**activation_parameters);stages.append(('activation',result))
        final=BristleState(1,result.anchor,state.history_velocity,result.stored_history_float32)
        return BristleDispatch(final,'activation',result.world_force,result.world_torque,result.damping_power,0.,result.effective_load,result.history,tuple(stages))
    if load<=0:
        #98cbb6..cd7a bypasses world force/torque accumulation. Scratch tangent
        #register values are unspecified; these zeros mean no accumulated force.
        final=BristleState(0,state.anchor,state.history_velocity,_f32(history))
        return BristleDispatch(final,'nonpositive_load_state_clear', (0.,0.,0.),(0.,0.,0.),0.,0.,load,history,())
    damping_power=0.
    if state.code==1:
        trial=sticking_trial(anchor=state.anchor,effective_load=load,**args);stages.append(('sticking_trial',trial))
        damping_power=trial.damping_power
        if trial.branch=='stick':
            final=BristleState(1,state.anchor,state.history_velocity,_f32(history))
            return BristleDispatch(final,'stick',trial.world_force,trial.world_torque,damping_power,0.,load,history,tuple(stages))
        update=transition(2);history=update.updated_history;load=update.effective_load
        restick_load=None
    else:
        velocity=common['tangent_velocity'];dot=velocity[1]*state.history_velocity[1]+velocity[0]*state.history_velocity[0]
        restick_load=None
        if dot<=0:
            update=transition(1);history=update.updated_history;restick_load=update.effective_load
    result=sliding_continuation(entry_state=state.code,history_velocity=state.history_velocity,effective_load=load,
        inverse_spring=common['inverse_spring'],kinetic_coefficient=common['kinetic_coefficient'],rsqrtss=rsqrtss,
        restick_effective_load=restick_load,**args)
    stages.append(('sliding_continuation',result))
    if restick_load is not None:load=restick_load
    final=BristleState(result.next_state,result.anchor,result.history_velocity,_f32(history))
    branch='stick_to_slide' if state.code==1 else 'slide_to_stick' if result.next_state==1 else 'slide'
    return BristleDispatch(final,branch,result.world_force,result.world_torque,damping_power,result.sliding_power_unscaled,load,history,tuple(stages))
