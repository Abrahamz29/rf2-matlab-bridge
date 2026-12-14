"""Bounded bristle force replay with explicit prepared/source inputs.

The default first-bristle replay omits thermal mutation. The two-bristle caller
supplies cached geometry, a selected index and an explicit prephase callback;
curves remain frozen before that callback. Outer contact removal is not inferred.
"""
import math
from .runtime_contact_geometry import prepare_contact_geometry
from .runtime_contact_load import patch_half_load,normal_contact_load
from .runtime_contact_friction import normalized_terrain_channels,contact_friction_inputs
from .runtime_logspeed import log_speed_coordinate
from .runtime_friction import prepared_curve
from .runtime_bristle_inputs import initial_history,prepared_relaxation,dispatcher_material_inputs
from .runtime_bristle_dispatch import dispatch_bristle
from .runtime_bristle_sliding import transition_load


def replay_first_bristle(*,state,packed_states,dt,geometry_inputs,patch_inputs,velocity_inputs,
                         cache,runtime_friction,contact_temperature,degradation_coordinate,wear_grip,
                         degradation_table,surface_table,material,curves,wlf_inputs,
                         pressure_runtime,pressure_coefficients,static_rate,kinetic_rate,rsqrtss,
                         prepared_geometry=None,bristle_index=0,thermal_prephase=None):
    """All offsets dictionaries omit0x; cache uses bounded snapshot field names.

    material contains source-produced springs/dampers/adhesion and inverse area.
    Geometry uses updated lookup but pre-step pose; velocity inputs must use
    the post-lookup inertia correction. Native dt is supplied by the caller.
    """
    if not math.isfinite(dt) or dt<=0:raise ValueError('Explicit positive native timestep required')
    if bristle_index not in (0,1):raise ValueError('Bristle index must be0 or1')
    if type(packed_states) is not int or not 0<=packed_states<=255 or ((packed_states>>(2*bristle_index))&3)!=state.code:
        raise ValueError('Captured packed state byte matching selected bristle required')
    geometry=prepare_contact_geometry(**geometry_inputs) if prepared_geometry is None else prepared_geometry
    stages={'geometry':geometry,'dt':dt}
    if packed_states==0 and geometry.positive_depth_count==0:
        return dict(status='whole_contact_gate_noop',stages=stages,dispatch=None)
    patch=patch_half_load(depth=geometry.depths[bristle_index],state_code=state.code,tangent1=geometry.tangent1,
                          angular_direction=geometry.directions[bristle_index],**patch_inputs)
    if geometry.bristle_velocity_offsets is not None:
        offset=geometry.bristle_velocity_offsets[bristle_index]
        velocity_inputs={**velocity_inputs,'linear_velocity':tuple(
            v+dv for v,dv in zip(velocity_inputs['linear_velocity'],offset,strict=True))}
    normal=normal_contact_load(projected_point=geometry.projected_points[bristle_index],ring_center=geometry_inputs['ring_center'],
        tangent0=geometry.tangent0,normal=geometry.normal,tangent1=geometry.tangent1,
        patch_half_load=patch['half_load'],state_code=state.code,**velocity_inputs)
    stages.update(patch=patch,normal=normal)
    if not normal['enter_dispatch']:
        return dict(status='negative_new_load_noop',stages=stages,dispatch=None)
    channels=normalized_terrain_channels(center_offset=geometry.offsets[2],center_depth=geometry.depths[2],normal=geometry.normal,
        ring_center=geometry_inputs['ring_center'],origin_xz=cache['origin_xz'],coefficients=cache['barycentric_coefficients'],vertex_rgba=cache['vertex_rgba'])
    terrain={key.removeprefix('0x'):value for key,value in cache['terrain_fields'].items()}
    friction=contact_friction_inputs(channels=channels['channels'],terrain=terrain,runtime=runtime_friction,
        contact_temperature=contact_temperature,degradation_coordinate=degradation_coordinate,degradation_multiplier=wear_grip,
        degradation_table=degradation_table,surface_table=surface_table,surface_index=cache['surface_index_58'])
    log=log_speed_coordinate(normal['velocity0'],normal['velocity1'],contact_temperature=contact_temperature,
        terrain_temperature=friction['ground_temperature'],**wlf_inputs)
    static_curve=prepared_curve(curves['838'],log.mixed_temperature).value
    kinetic_curve=prepared_curve(curves['898'],log.coordinate).value
    relax_s=prepared_relaxation(dt,static_rate);relax_k=prepared_relaxation(dt,kinetic_rate)
    history=initial_history(state_code=state.code,stored_history=state.micro_history_float32,
        static_curve=static_curve,kinetic_curve=kinetic_curve,material_1c0=material['1c0'],material_1b8=material['1b8'],
        material_1d0=material['1d0'],material_1c8=material['1c8'],static_adhesion_scale=friction['static_adhesion_scale'],
        kinetic_adhesion_scale=friction['kinetic_adhesion_scale'],static_relaxation=relax_s,kinetic_relaxation=relax_k,
        normal_load=normal['normal_load'],normal_heat_input=normal['damping_force'],auxiliary_normal=patch['half_load'],area_weight=friction['area_weight'])
    if thermal_prephase is not None:
        stages['thermal_prephase']=thermal_prephase(history=history,normal=normal,friction=friction)
    prepared=dispatcher_material_inputs(history=history,log_speed=log,material=material,pressure_runtime=pressure_runtime,
        pressure_coefficients=pressure_coefficients,curves=curves,mix_inputs=friction['mix_inputs'],surface_table=surface_table,
        surface_index=cache['surface_index_58'],local_17e0=friction['wet'])
    common=dict(contact_point=geometry.projected_points[bristle_index],ring_center=geometry_inputs['ring_center'],
        tangent0=geometry.tangent0,normal=geometry.normal,tangent1=geometry.tangent1,
        tangent_velocity=(normal['velocity0'],normal['velocity1']),**prepared['common_material'])
    activation=dict(normal_velocity=normal['normal_velocity'],penetration=geometry.depths[bristle_index],dt=dt,
        static_curve_value=static_curve,material_1c0=material['1c0'],material_1b8=material['1b8'],
        static_adhesion_scale=friction['static_adhesion_scale'],static_relaxation=relax_s)
    def transition(**inputs):
        target=inputs.pop('to_state');inputs.pop('from_state')
        kinetic=target==2
        return transition_load(**inputs,material_input=kinetic_curve if kinetic else static_curve,
            material_slope=material['1d0' if kinetic else '1c0'],material_intercept=material['1c8' if kinetic else '1b8'],
            adhesion_scale=friction['kinetic_adhesion_scale' if kinetic else 'static_adhesion_scale'],relaxation=relax_k if kinetic else relax_s)
    result=dispatch_bristle(state,common=common,prepared_history=history.history,effective_load=history.effective_load_after_area,
        activation_parameters=activation,transition_provider=transition,rsqrtss=rsqrtss)
    stages.update(channels=channels,friction=friction,log_speed=log,static_curve=static_curve,kinetic_curve=kinetic_curve,
                  relaxation=(relax_s,relax_k),initial_history=history,material_inputs=prepared)
    return dict(status=result.branch,stages=stages,dispatch=result)
