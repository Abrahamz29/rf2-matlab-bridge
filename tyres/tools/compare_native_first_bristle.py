"""Source/prepared first-bristle replay versus one native SingleTimestep pair."""
import argparse
from dataclasses import asdict,is_dataclass
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from compare_native_runtime_lookup import compare as compare_lookup
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.runtime_source_area import source_material_areas
from tyres.reconstruction.runtime_source_friction import source_friction_inputs,source_adhesion_material
from tyres.reconstruction.runtime_source_pressure import pressure_from_tgm
from tyres.reconstruction.runtime_bristle_inputs import prepare_spring_damping
from tyres.reconstruction.runtime_contact_load import patch_weights,source_normal_damping_from_tgm
from tyres.reconstruction.runtime_contact_geometry import profile_from_runtime52
from tyres.reconstruction.runtime_inertia_update import force_phase_angular_velocity
from tyres.reconstruction.runtime_bristle_dispatch import BristleState
from tyres.reconstruction.runtime_first_bristle import replay_first_bristle
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_two_bristles import replay_two_bristles
from tyres.reconstruction.runtime_heat_wear import DepthState
from tyres.reconstruction.runtime_thermal_schedule import thermal_sector_schedule
from tyres.reconstruction.runtime_sector_contact_prephase import prepare_sector_contact_states


def compare(source,table,before_path,after_path,dll,*,two_bristles=False,sector_prephase=False):
    lookup=compare_lookup(table,before_path,after_path)
    if lookup['exact_values']!=52:raise ValueError('Updated source lookup must match52fields')
    model=load_tgm(source);areas=source_material_areas(model);friction_source=source_friction_inputs(model);pressure=pressure_from_tgm(model)
    before=json.loads(before_path.read_bytes());after=json.loads(after_path.read_bytes())
    if model.sha256!=before['tgm_sha256']:raise ValueError('Source identity mismatch')
    controller=before['realtime_controller'];dt=controller['single_step_dt']
    if controller['test_mode']>-2 or dt is None or controller['pending_single_step']!=0:raise ValueError('Verified normal SingleTimestep controller required')
    after_controller=after['realtime_controller']
    for key in ('test_mode','sample_rate','single_step_dt','time_multiplier','pending_single_step'):
        if controller[key]!=after_controller[key]:raise ValueError('Controller setting changed across replay pair: '+key)
    pre=before['runtime_contacts'];post=after['runtime_contacts'];normal_inputs=pre['normal_load_inputs'];spring=pre['spring_inputs']
    inertia=force_phase_angular_velocity(runtime52=lookup['reconstructed'],old_material_inertia=normal_inputs['cached_inertia'],
        angular_momentum=normal_inputs['angular_momentum'],axis_a=pre['axis_a'],axis_b=pre['axis_b'],axis_c=pre['axis_c'])
    omega=inertia['angular_velocity'];r2=(omega[0]*omega[0]+omega[1]*omega[1])+omega[2]*omega[2]
    temperature=spring['segment_temperatures'][0]
    for value in spring['segment_temperatures'][1:]:temperature=temperature+value
    temperature*=spring['temperature_scale']
    runtime_patch={k.removeprefix('0x'):v for k,v in pre['patch_lookup']['runtime_fields'].items()}
    weights=patch_weights(absolute_pressure=spring['absolute_pressure'],carcass_temperature=temperature,angular_velocity=omega,runtime=runtime_patch)
    cache=pre['friction_cache'];runtime_friction={k.removeprefix('0x'):v for k,v in cache['runtime_fields'].items()}
    association={row['pool_index']:row for row in cache['contact_associations']};native_by_pool={row['pool_index']:row for row in post['contacts']}
    normal_source=source_normal_damping_from_tgm(model);rsqrtss=load_rsqrtss(str(dll));rows=[]
    schedule=None;sector_result=None
    if sector_prephase and not two_bristles:raise ValueError('Sector prephase requires two-bristle thermal replay')
    if two_bristles:
        thermal=pre['thermal_inputs'];schedule=thermal_sector_schedule(thermal['sector_phase'],dt,thermal['sector_cells'])
        for key in ('thermal_enabled','wear_enabled'):
            if thermal[key]!=post['thermal_inputs'][key]:raise ValueError('Thermal/wear flag changed across replay pair')
        if schedule['final_phase']!=post['thermal_inputs']['sector_phase']:raise ValueError('Thermal schedule phase mismatch')
        if sector_prephase:sector_result=prepare_sector_contact_states(pre,dt)
    for contact in pre['contacts']:
        if sector_result is not None:contact=dict(contact,**sector_result['contacts'][contact['pool_index']])
        pool=contact['pool_index'];m=contact['material_index'];assoc=association[pool]
        if two_bristles and not sector_prephase and contact['geometry_cell'] in schedule['affected_cells']:
            rows.append(dict(pool_index=pool,status='sector_heat_prephase_not_reconstructed'));continue
        if assoc['resolved_cache_index'] is None or pool not in native_by_pool:
            rows.append(dict(pool_index=pool,status='unresolved_cache_or_missing_post_contact'));continue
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
            cache=cache['records'][str(assoc['resolved_cache_index'])],runtime_friction=runtime_friction,
            contact_temperature=contact['temperature_20'],degradation_coordinate=contact['degradation_coordinate_f0'],wear_grip=contact['wear_grip_f8'],
            degradation_table=cache['degradation_table'],surface_table=cache['surface_triples'],material=material,curves=friction_source['curve_blocks'],
            wlf_inputs=friction_source['log_speed_kwargs'],pressure_runtime={key:pressure['runtime_'+key] for key in ('7c8','7cc','7d0')},
            pressure_coefficients=pressure['coefficients'],static_rate=areas['source_constants']['rates']['748'],kinetic_rate=areas['source_constants']['rates']['750'],rsqrtss=rsqrtss)
        if two_bristles:
            state1=BristleState((contact['packed_states']>>2)&3,tuple(contact['anchors'][1]),tuple(contact['history_velocity'][1]),contact['micro_history_b8'][1])
            ti=contact['thermal_state'];tm={k.removeprefix('0x'):v for k,v in thermal['materials'][m].items()}
            tr={k.removeprefix('0x'):v for k,v in thermal['runtime_fields'].items()}
            bristle_inputs={k:v for k,v in replay_inputs.items() if k not in ('state','packed_states','dt','geometry_inputs','contact_temperature','wear_grip')}
            replay=replay_two_bristles(states=(state,state1),packed_states=contact['packed_states'],active_index=contact['active_index'],dt=dt,geometry_inputs=geometry,
                thermal_state=DepthState(tuple(ti['temperatures']),ti['thickness_30'],ti['reciprocal_38'],tuple(ti['coefficients_40_58'])),
                remaining_time_28=ti['remaining_time_28'],wear_grip=contact['wear_grip_f8'],thermal_enabled=thermal['thermal_enabled'],
                wear_enabled=thermal['wear_enabled'],thermal_material=tm,thermal_runtime=tr,sector_prephase_applied=True,
                post_thermal_inputs=dict(abrasion_origin_a48=tr['a48'],abrasion_scale_a50=tr['a50'],abrasion_table=thermal['abrasion_table'],wear_grip_table=thermal['wear_grip_table']),
                bristle_inputs=bristle_inputs)
            native=native_by_pool[pool];comparison=None
            if replay['status']=='two_bristles_complete':
                comparison=dict(state_equal=replay['packed_states']==native['packed_states'],
                    anchor_errors=tuple(a-b for j,s in enumerate(replay['states']) for a,b in zip(s.anchor,native['anchors'][j])),
                    history_velocity_errors=tuple(a-b for j,s in enumerate(replay['states']) for a,b in zip(s.history_velocity,native['history_velocity'][j])),
                    micro_history_error=max(abs(s.micro_history_float32-native['micro_history_b8'][j]) for j,s in enumerate(replay['states'])),
                    temperature_errors=tuple(a-b for a,b in zip(replay['thermal_state'].temperatures,native['thermal_state']['temperatures'])),
                    thickness_error=replay['thermal_state'].thickness_30-native['thermal_state']['thickness_30'],
                    reciprocal_error=replay['thermal_state'].reciprocal_38-native['thermal_state']['reciprocal_38'],
                    transfer_coefficient_errors=tuple(a-b for a,b in zip(replay['thermal_state'].coefficients_40_58,native['thermal_state']['coefficients_40_58'])),
                    remaining_time_error=replay['remaining_time_28']-native['thermal_state']['remaining_time_28'],
                    wear_grip_error=replay['wear_grip']-native['wear_grip_f8'])
            rows.append(dict(pool_index=pool,old_state=state.code,status=replay['status'],comparison=comparison,replay=replay))
            continue
        replay=replay_first_bristle(**replay_inputs)
        native=native_by_pool[pool];dispatch=replay['dispatch'];comparison=None
        if dispatch is not None and dispatch.world_force is not None:
            comparison=dict(state_equal=dispatch.state.code==(native['packed_states']&3),
                anchor_errors=tuple(a-b for a,b in zip(dispatch.state.anchor,native['anchors'][0])),
                history_velocity_errors=tuple(a-b for a,b in zip(dispatch.state.history_velocity,native['history_velocity'][0])),
                micro_history_error=dispatch.state.micro_history_float32-native['micro_history_b8'][0])
        rows.append(dict(pool_index=pool,old_state=state.code,status=replay['status'],comparison=comparison,replay=replay))
    compared=[row['comparison'] for row in rows if row.get('comparison') is not None]
    return dict(source_sha256=model.sha256,artifacts=lookup['artifacts'],dt=dt,inertia=inertia,thermal_schedule=schedule,
        sector_prephase_stages=None if sector_result is None else sector_result['stages'],
        sector_affected_precontacts=0 if sector_result is None else sum(c['sector_affected'] for c in sector_result['contacts'].values()),rows=rows,
        compared_contacts=len(compared),compared_bristles=len(compared)*(2 if two_bristles else 1),
        state_matching_contacts=sum(c['state_equal'] for c in compared),state_matches=sum(c['state_equal'] for c in compared)*(2 if two_bristles else 1),
        maximum_anchor_error=max((abs(v) for c in compared for v in c['anchor_errors']),default=None),
        maximum_history_velocity_error=max((abs(v) for c in compared for v in c['history_velocity_errors']),default=None),
        maximum_micro_history_error=max((abs(c['micro_history_error']) for c in compared),default=None),
        maximum_temperature_error=max((abs(v) for c in compared for v in c.get('temperature_errors',())),default=None),
        maximum_thickness_error=max((abs(c.get('thickness_error',0)) for c in compared),default=None),
        maximum_reciprocal_error=max((abs(c.get('reciprocal_error',0)) for c in compared),default=None),
        maximum_transfer_coefficient_error=max((abs(v) for c in compared for v in c.get('transfer_coefficient_errors',())),default=None),
        limitations=['Only existing first bristles with resolved pre-cache and retained post-contact are compared',
                    ('Sector prephase composed from captured grid/material inputs; final collision/removal topology remains external' if sector_prephase else 'Sector-affected contacts excluded; collision/removal remain external' if two_bristles else 'Collision phase/contact removal remains outside replay; no bristle1 thermal update'),
                    'Native forces are stack temporaries; comparison uses persistent state/anchor/history only'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('source','table','before','after','dll'):parser.add_argument(name,type=Path)
    parser.add_argument('--out',type=Path,required=True);parser.add_argument('--two-bristles',action='store_true');parser.add_argument('--sector-prephase',action='store_true');args=parser.parse_args()
    if args.out.exists():parser.error('Choose a new output path')
    report=compare(args.source,args.table,args.before,args.after,args.dll,two_bristles=args.two_bristles,sector_prephase=args.sector_prephase)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False,default=lambda value:asdict(value) if is_dataclass(value) else str(value))+'\n',encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('compared_bristles','state_matches','maximum_anchor_error','maximum_history_velocity_error','maximum_micro_history_error','maximum_temperature_error','maximum_thickness_error','maximum_reciprocal_error','maximum_transfer_coefficient_error')}))
