"""Ordered two-bristle replay with native thermal/wear phases and fixed geometry."""
from .runtime_contact_geometry import prepare_contact_geometry
from .runtime_first_bristle import replay_first_bristle
from .runtime_thermal_contact import pre_bristle_thermal,post_bristle_thermal
from .runtime_contact_removal import contact_removal_decision


def replay_two_bristles(*,states,packed_states,active_index,dt,geometry_inputs,thermal_state,remaining_time_28,
                        wear_grip,thermal_enabled,wear_enabled,thermal_material,thermal_runtime,
                        post_thermal_inputs,bristle_inputs,sector_prephase_applied,removal_prior_state1=None,
                        prepared_geometry=None):
    """Caller must establish no omitted sector98d510 update for this contact.

    ``sector_prephase_applied`` is an explicit evidence/admission flag, not a
    synthetic sector solver. Unsupported contact-management branches stop replay
    and return the partial stages without fabricating subsequent state.
    """
    if sector_prephase_applied is not True:
        raise ValueError('Sector prephase must be applied or independently excluded for this contact')
    states=tuple(states)
    if len(states)!=2:raise ValueError('Two captured bristle states required')
    geometry=prepare_contact_geometry(**geometry_inputs) if prepared_geometry is None else prepared_geometry
    current=thermal_state;timer=remaining_time_28;grip=wear_grip;rows=[];final=[];removed=False
    totals=dict(normal_power_13d8=0.,damping_power_13e0=0.,sliding_power_13e8=0.,abrasion_rate_13f0=0.)
    for j,state in enumerate(states):
        def prephase(*,history,normal,friction):
            nonlocal current,timer
            pre=pre_bristle_thermal(current,thermal_enabled=thermal_enabled,dt=dt,remaining_time_28=timer,
                normal_power_force=history.normal_heat_input,local_1898=normal['normal_velocity'],
                effective_load_before_area=history.effective_load_before_area,temperature_1780=friction['ground_temperature'],
                local_1650=friction['damp'],local_17e0=friction['wet'],material=thermal_material,runtime=thermal_runtime)
            current=pre.state;timer=pre.remaining_time_28
            totals['normal_power_13d8']+=pre.normal_power_increment_13d8
            return pre
        result=replay_first_bristle(state=state,packed_states=packed_states,dt=dt,geometry_inputs=geometry_inputs,
            prepared_geometry=geometry,bristle_index=j,thermal_prephase=prephase,
            contact_temperature=current.temperatures[4],wear_grip=grip,**bristle_inputs)
        dispatch=result['dispatch'];rows.append(dict(bristle=j,replay=result))
        if result['status'] in ('whole_contact_gate_noop','negative_new_load_noop'):
            final.append(state)
            rows[-1]['post_thermal']=None
            continue
        if dispatch is None or dispatch.world_force is None:
            return dict(status='partial_unsupported_contact_management',bristles=rows,thermal_state=current,
                        remaining_time_28=timer,wear_grip=grip,diagnostics=totals,geometry=geometry)
        if dispatch.branch=='nonpositive_load_state_clear':
            #98cbd1 reads the local scratch slot, not the other packed bit.
            #At j0, j1 has not yet overwritten the preceding contact's slot.
            if j==0 and removal_prior_state1 is None and active_index>=0 and not removed:
                raise ValueError('Removal reads unknown incoming j1 scratch state')
            other=removal_prior_state1 if j==0 else final[0].code
            if other is None:other=0 # inactive records bypass the native read
            removal=contact_removal_decision(prior_state=state.code,other_state=other,active_index=-1 if removed else active_index,
                offsets=geometry.offsets,normal=geometry.normal,angular_velocity=bristle_inputs['velocity_inputs']['angular_velocity'],
                linear_velocity=bristle_inputs['velocity_inputs']['linear_velocity'])
            rows[-1]['removal_decision']=removal
            removed=removed or removal['remove']
        post=post_bristle_thermal(current,thermal_enabled=thermal_enabled,wear_enabled=wear_enabled,dt=dt,
            sliding_power_unscaled=dispatch.sliding_power_unscaled,
            sliding_energy_multiplier=result['stages']['material_inputs']['sliding_energy_multiplier'],
            damping_power=dispatch.damping_power,log_coordinate=result['stages']['log_speed'].coordinate,
            material=thermal_material,**post_thermal_inputs)
        current=post.state
        if post.wear_grip is not None:grip=post.wear_grip
        rows[-1]['post_thermal']=post;final.append(dispatch.state)
        totals['damping_power_13e0']+=dispatch.damping_power
        totals['sliding_power_13e8']+=post.sliding_power_scaled
        totals['abrasion_rate_13f0']+=post.abrasion_rate_increment_13f0
    return dict(status='two_bristles_complete',bristles=rows,states=tuple(final),packed_states=final[0].code+4*final[1].code,
                thermal_state=current,remaining_time_28=timer,wear_grip=grip,diagnostics=totals,geometry=geometry,removed=removed)
