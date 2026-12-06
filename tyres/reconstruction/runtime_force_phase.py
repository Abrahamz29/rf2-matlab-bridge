"""Closed989870 contact replay on a bounded onEnter capture.

Source constants come from TGM; force-phase dynamics must come from the hook.
No collision initialization or sector prephase is synthesized here.
"""
from copy import deepcopy
import math
from .runtime_active_contacts import replay_active_contacts
from .runtime_prepared_contact import replay_prepared_contact
from .runtime_source_area import source_material_areas
from .runtime_source_friction import source_friction_inputs
from .runtime_source_pressure import pressure_from_tgm
from .runtime_source_thermal import source_thermal_materials
from .runtime_source_wear import source_wear_tables
from .runtime_contact_load import patch_weights,source_normal_damping_from_tgm
from .runtime_friction import PreparedPressureCoefficients
from .runtime_logspeed import PreparedLogSpeedTable


def prepare_force_material_inputs(model, *, initializer_wear_scale=1.0):
    """Source-derived material data shared by all invocations in one scene."""
    pressure = pressure_from_tgm(model)
    pressure['coefficients'] = PreparedPressureCoefficients(pressure['coefficients'])
    return dict(source_thermal=source_thermal_materials(model),
                source_wear=source_wear_tables(model, initializer_wear_scale=initializer_wear_scale),
                friction_source=source_friction_inputs(model), areas=source_material_areas(model),
                pressure=pressure, normal_source=source_normal_damping_from_tgm(model))


def replay_force_phase(model, before_runtime_contacts, enter_runtime_contacts, *, dt,
                       initial_force, initial_torque, rsqrtss, initial_removal_state1=None,
                       initializer_wear_scale=1.0, log_speed_table=None,
                       prepared_material_inputs=None, prepared_geometry_by_pool=None):
    """Overlay dynamic onEnter data on bounded stable before constants.

    Required onEnter keys prevent accidentally using idle-before dynamics. The
    caller must bind both captures to the same runtime pointer, executable/source
    hashes and single invocation. Every admitted active contact is replayed.
    """
    required=('contacts','friction_cache','runtime52','spring_inputs','normal_load_inputs',
              'axis_a','axis_b','axis_c','ring_center','patch_lookup','thermal_inputs')
    missing=[k for k in required if k not in enter_runtime_contacts]
    if missing:raise ValueError('Missing force-phase fields: '+', '.join(missing))
    if prepared_material_inputs is None:
        pre=deepcopy(before_runtime_contacts)
        pre.update(deepcopy(enter_runtime_contacts))
        materials=prepare_force_material_inputs(model,initializer_wear_scale=initializer_wear_scale)
    else:
        # Live decoder produces a private per-call mapping. Replay reads it
        # while the original tables stay resident in the owning static scene.
        pre=dict(before_runtime_contacts, **enter_runtime_contacts)
        materials=prepared_material_inputs
    contacts=pre['contacts']
    if [c['active_index'] for c in contacts]!=list(range(len(contacts))):
        raise ValueError('Force-phase contacts must be complete and in active-list order')
    by_pool={c['pool_index']:c for c in contacts}
    if len(by_pool)!=len(contacts):raise ValueError('Duplicate force-phase pool index')
    spring=pre['spring_inputs'];normal=pre['normal_load_inputs'];omega=spring['angular_velocity']
    r2=(omega[0]*omega[0]+omega[1]*omega[1])+omega[2]*omega[2]
    # This is the stored current lookup input, not a recomputed idle-before mean.
    temperature=spring['stored_carcass_temperature']
    runtime_patch={k.removeprefix('0x'):v for k,v in pre['patch_lookup']['runtime_fields'].items()}
    weights=patch_weights(absolute_pressure=spring['absolute_pressure'],carcass_temperature=temperature,angular_velocity=omega,runtime=runtime_patch)
    cache=pre['friction_cache']
    friction_source=materials['friction_source']
    if log_speed_table is not None:
        friction_source={**friction_source,'log_speed_kwargs':{
            **friction_source['log_speed_kwargs'],'table':(
                log_speed_table if isinstance(log_speed_table,PreparedLogSpeedTable) else tuple(log_speed_table))}}
    associations = {record['pool_index']: record for record in cache['contact_associations']}
    context=dict(pre=pre,lookup={'reconstructed':pre['runtime52']},areas=materials['areas'],
        source_thermal=materials['source_thermal'],source_wear=materials['source_wear'],
        spring=spring,temperature=temperature,r2=r2,friction_source=friction_source,pressure=materials['pressure'],
        runtime_patch=runtime_patch,weights=weights,omega=omega,normal_inputs=normal,normal_source=materials['normal_source'],
        cache=cache,cache_associations=associations,
        runtime_friction={k.removeprefix('0x'):v for k,v in cache['runtime_fields'].items()},rsqrtss=rsqrtss,dt=dt)
    scratch_state1=initial_removal_state1
    def replay(pool,index):
        nonlocal scratch_state1
        contact=dict(by_pool[pool],active_index=index)
        geometry = None if prepared_geometry_by_pool is None else prepared_geometry_by_pool[pool]
        result=replay_prepared_contact(contact,removal_prior_state1=scratch_state1,prepared_geometry=geometry,**context)
        #Whole-contact gate precedes both local scratch writes. Every entered
        #j1 writes its state, even when its negative-new-load branch is skipped.
        if result['bristles'][0]['replay']['status']!='whole_contact_gate_noop':
            scratch_state1=result['states'][1].code
        return result
    result=replay_active_contacts([c['pool_index'] for c in contacts],replay,
                                  initial_force=initial_force,initial_torque=initial_torque)
    source_thermal=materials['source_thermal']
    result['source_thermal_coverage']=dict(source_sha256=model.sha256,material_indices=tuple(range(1,8)),
        replaced_offsets=tuple(source_thermal['materials'][1]['fields']),
        runtime_offsets=tuple(source_thermal['runtime_fields']),
        source_wear=dict(source_sha256=model.sha256,initializer_wear_scale=initializer_wear_scale,
            offsets=('0xa48','0xa50'),abrasion_entries=32,wear_grip_entries=32),
        remaining_inputs='Thermal flags and dynamic state remain captured; contact thermal constants/tables are source-produced' )
    return result



def validate_phase_pair(enter, leave):
    """Reject incomplete boundary evidence before running any reconstruction."""
    if enter['phase']!='989870_enter' or leave['phase']!='989870_leave':
        raise ValueError('Exact989870 boundary phases required')
    if enter['invocation']!=leave['invocation'] or enter['runtime']!=leave['runtime']:
        raise ValueError('Hook invocation/runtime mismatch')
    for envelope in (enter,leave):
        for key in ('force','torque'):
            values=envelope[key]
            if len(values)!=3 or not all(math.isfinite(v) for v in values):
                raise ValueError('Complete finite force/torque vectors required')
        contacts=envelope['runtime_contacts']['contacts']
        pools=[c['pool_index'] for c in contacts]
        if len(set(pools))!=len(pools):raise ValueError('Duplicate boundary pool record')
        for contact in contacts:
            for key,width in (('anchors',3),('history_velocity',2)):
                rows=contact[key]
                if len(rows)!=2 or any(len(row)!=width or not all(map(math.isfinite,row)) for row in rows):
                    raise ValueError('Incomplete bristle boundary state')
            thermal=contact['thermal_state']
            for key,size in (('temperatures',5),('coefficients_40_58',4)):
                values=thermal[key]
                if len(values)!=size or not all(map(math.isfinite,values)):
                    raise ValueError('Incomplete thermal boundary state')
    entering={c['pool_index'] for c in enter['runtime_contacts']['contacts']}
    leaving={c['pool_index'] for c in leave['runtime_contacts']['contacts']}
    if entering!=leaving:raise ValueError('Leave must retain every entry pool record, including removals')
    active=leave['active_pool_indices']
    if len(set(active))!=len(active) or not set(active)<=leaving:
        raise ValueError('Invalid leave active list')
    indices={c['pool_index']:c['active_index'] for c in leave['runtime_contacts']['contacts']}
    expected={pool:i for i,pool in enumerate(active)}
    if any(index!=expected.get(pool,-1) for pool,index in indices.items()):
        raise ValueError('Leave active indices disagree with pointer order')


def compare_force_phase(model, before_runtime_contacts, enter, leave, *, dt, rsqrtss):
    """Compare exact-boundary envelopes: runtime_contacts, force and torque.

    Leave records must include every entry pool record, including removed rows.
    Force is compared now; torque remains explicitly pre-tail until that native
    correction is supplied. No final-idle snapshot is accepted as an epoch claim.
    """
    validate_phase_pair(enter,leave)
    result=replay_force_phase(model,before_runtime_contacts,enter['runtime_contacts'],dt=dt,
        initial_force=enter['force'],initial_torque=enter['torque'],rsqrtss=rsqrtss)
    after={c['pool_index']:c for c in leave['runtime_contacts']['contacts']}
    comparisons=[]
    for row in result['contacts']:
        pool=row['pool_index'];native=after[pool];replay=row['result']
        comparisons.append(dict(pool_index=pool,packed_states_equal=replay['packed_states']==native['packed_states'],
            active_index_equal=result['active_indices'][pool]==native['active_index'],
            anchor_errors=tuple(a-b for j,state in enumerate(replay['states']) for a,b in zip(state.anchor,native['anchors'][j])),
            history_velocity_errors=tuple(a-b for j,state in enumerate(replay['states']) for a,b in zip(state.history_velocity,native['history_velocity'][j])),
            micro_history_errors=tuple(state.micro_history_float32-native['micro_history_b8'][j] for j,state in enumerate(replay['states'])),
            temperature_errors=tuple(a-b for a,b in zip(replay['thermal_state'].temperatures,native['thermal_state']['temperatures'])),
            thickness_error=replay['thermal_state'].thickness_30-native['thermal_state']['thickness_30'],
            reciprocal_error=replay['thermal_state'].reciprocal_38-native['thermal_state']['reciprocal_38'],
            coupling_errors=tuple(a-b for a,b in zip(replay['thermal_state'].coefficients_40_58,native['thermal_state']['coefficients_40_58'])),
            remaining_time_error=replay['remaining_time_28']-native['thermal_state']['remaining_time_28'],
            wear_grip_error=replay['wear_grip']-native['wear_grip_f8']))
    from .runtime_contact_torque_tail import apply_contact_torque_tail
    tail=apply_contact_torque_tail(result,axis_a=enter['runtime_contacts']['axis_a'],ring_center=enter['runtime_contacts']['ring_center'])
    expected_active=tuple(leave['active_pool_indices'])
    return dict(replay=result,contacts=comparisons,active_list_equal=result['active_pool_indices']==expected_active,
        force_errors=tuple(a-b for a,b in zip(result['force_before_tail'],leave['force'])),
        torque_comparison=dict(tail=tail,errors=tuple(a-b for a,b in zip(tail['torque_after_tail'],leave['torque']))),torque_limitation=None)
