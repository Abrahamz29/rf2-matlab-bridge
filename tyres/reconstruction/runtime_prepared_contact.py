"""Replay a prepared force-phase contact from source constants and captured inputs."""
from tyres.reconstruction.runtime_bristle_inputs import prepare_spring_damping
from tyres.reconstruction.runtime_source_friction import source_adhesion_material
from tyres.reconstruction.runtime_contact_geometry import profile_from_runtime52
from tyres.reconstruction.runtime_bristle_dispatch import BristleState
from tyres.reconstruction.runtime_heat_wear import DepthState
from tyres.reconstruction.runtime_two_bristles import replay_two_bristles


def replay_prepared_contact(contact, *, pre, lookup, areas, spring, temperature, r2,
                            friction_source, pressure, runtime_patch, weights, omega,
                            normal_inputs, normal_source, cache, runtime_friction,
                            rsqrtss, dt, removal_prior_state1=None, source_thermal=None, source_wear=None):
    m=contact['material_index'];pool=contact['pool_index'];thermal=pre['thermal_inputs']
    association={r['pool_index']:r for r in cache['contact_associations']}
    assoc=association[pool]
    if assoc['resolved_cache_index'] is None:
        raise ValueError('Native cache initialization required; unresolved contact cannot be replayed')
    material_trace=areas['descriptors'][m];material=prepare_spring_damping(previous_f88=spring['previous_or_next_f88'],
        pressure=spring['absolute_pressure']-101325.,temperature=temperature,rotation_squared=r2,**material_trace['spring_constants'])
    material.update(source_adhesion_material(friction_source,material_area=material_trace['trace']['area'],
        static_diffusive_adhesion=friction_source['source']['StaticDiffusiveAdhesion'],
        sliding_diffusive_adhesion=friction_source['source']['SlidingDiffusiveAdhesion'])['fields'])
    material['50']=1./material_trace['trace']['area']
    geometry=dict(axis_a=pre['axis_a'],axis_b=pre['axis_b'],axis_c=pre['axis_c'],ring_center=pre['ring_center'],normal=contact['normal'],
        plane_constant=contact['plane_constant'],geometry_cell=contact['geometry_cell'],profile_float4=profile_from_runtime52(lookup['reconstructed'],m),
        material_thickness_68=contact['material_thickness_68'],remaining_thickness_30=contact['remaining_thickness_30'])
    state=BristleState(contact['packed_states']&3,tuple(contact['anchors'][0]),tuple(contact['history_velocity'][0]),contact['micro_history_b8'][0])
    replay_inputs=dict(state=state,packed_states=contact['packed_states'],dt=dt,geometry_inputs=geometry,patch_inputs=dict(runtime=runtime_patch,
        table=pre['patch_lookup']['material_tables'][m],weights=weights['weights']),velocity_inputs=dict(angular_velocity=omega,
        linear_velocity=normal_inputs['linear_velocity'],runtime_1260=normal_source['runtime_1260'],material_220=normal_source['materials'][m]['material_220']),
        cache=cache['records'][assoc['resolved_cache_index']] if assoc['resolved_cache_index'] in cache['records'] else cache['records'][str(assoc['resolved_cache_index'])],runtime_friction=runtime_friction,
        contact_temperature=contact['temperature_20'],degradation_coordinate=contact['degradation_coordinate_f0'],wear_grip=contact['wear_grip_f8'],
        degradation_table=cache['degradation_table'],surface_table=cache['surface_triples'],material=material,curves=friction_source['curve_blocks'],
        wlf_inputs=friction_source['log_speed_kwargs'],pressure_runtime={key:pressure['runtime_'+key] for key in ('7c8','7cc','7d0')},
        pressure_coefficients=pressure['coefficients'],static_rate=areas['source_constants']['rates']['748'],kinetic_rate=areas['source_constants']['rates']['750'],rsqrtss=rsqrtss)
    state1=BristleState((contact['packed_states']>>2)&3,tuple(contact['anchors'][1]),tuple(contact['history_velocity'][1]),contact['micro_history_b8'][1])
    ti=contact['thermal_state'];tm={k.removeprefix('0x'):v for k,v in thermal['materials'][m].items()}
    if source_thermal is not None:
        tm.update({k.removeprefix('0x'):v for k,v in source_thermal['materials'][m+1]['fields'].items()})
    tr={k.removeprefix('0x'):v for k,v in thermal['runtime_fields'].items()}
    if source_thermal is not None:tr.update({k.removeprefix('0x'):v for k,v in source_thermal['runtime_fields'].items()})
    if source_wear is not None:tr.update({k.removeprefix('0x'):v for k,v in source_wear['runtime_fields'].items()})
    bristle_inputs={k:v for k,v in replay_inputs.items() if k not in ('state','packed_states','dt','geometry_inputs','contact_temperature','wear_grip')}
    replay=replay_two_bristles(states=(state,state1),packed_states=contact['packed_states'],active_index=contact['active_index'],dt=dt,geometry_inputs=geometry,
        thermal_state=DepthState(tuple(ti['temperatures']),ti['thickness_30'],ti['reciprocal_38'],tuple(ti['coefficients_40_58'])),
        remaining_time_28=ti['remaining_time_28'],wear_grip=contact['wear_grip_f8'],thermal_enabled=thermal['thermal_enabled'],
        wear_enabled=thermal['wear_enabled'],thermal_material=tm,thermal_runtime=tr,sector_prephase_applied=True,
        post_thermal_inputs=dict(abrasion_origin_a48=tr['a48'],abrasion_scale_a50=tr['a50'],abrasion_table=(source_wear or thermal)['abrasion_table'],wear_grip_table=(source_wear or thermal)['wear_grip_table']),
        bristle_inputs=bristle_inputs,removal_prior_state1=removal_prior_state1)
    return replay
