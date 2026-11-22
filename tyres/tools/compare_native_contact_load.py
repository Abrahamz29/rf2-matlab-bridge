"""Composite normal-load reconstruction over one source-gated native RT step."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from compare_native_runtime_lookup import compare as compare_lookup
from tyres.reconstruction.runtime_contact_geometry import prepare_contact_geometry,profile_from_runtime52
from tyres.reconstruction.runtime_contact_load import patch_weights,patch_half_load,normal_contact_load
from tyres.reconstruction.runtime_inertia_update import force_phase_angular_velocity


def compare(table_path,before_path,after_path):
    lookup=compare_lookup(table_path,before_path,after_path)
    if lookup['exact_values']!=52:raise ValueError('Updated native lookup must independently match all52 source-table values')
    before=json.loads(before_path.read_bytes());after=json.loads(after_path.read_bytes())
    state=before['runtime_contacts'];post=after['runtime_contacts']
    pre_by_pool={row['pool_index']:row for row in state['contacts']}
    post_by_pool={row['pool_index']:row for row in post['contacts']}
    shared=pre_by_pool.keys() & post_by_pool.keys()
    topology=dict(before_count=state['active_count'],after_count=post['active_count'],
                  new_pool_indices=sorted(post_by_pool.keys()-pre_by_pool.keys()),
                  removed_pool_indices=sorted(pre_by_pool.keys()-post_by_pool.keys()),
                  changed_shared_fields={key:sum(pre_by_pool[i][key]!=post_by_pool[i][key] for i in shared)
                      for key in ('plane_constant','normal','candidate_depth_c0','surface_index','packed_states')})
    patch=state['patch_lookup'];runtime={key.removeprefix('0x'):value for key,value in patch['runtime_fields'].items()}
    inputs=state['spring_inputs'];normal_inputs=state['normal_load_inputs']
    inertia=None;force_omega=inputs['angular_velocity']
    if 'cached_inertia' in normal_inputs and 'angular_momentum' in normal_inputs:
        inertia=force_phase_angular_velocity(runtime52=lookup['reconstructed'],old_material_inertia=normal_inputs['cached_inertia'],
            angular_momentum=normal_inputs['angular_momentum'],axis_a=state['axis_a'],axis_b=state['axis_b'],axis_c=state['axis_c'])
        force_omega=inertia['angular_velocity']
    temperature=lookup['inputs']['temperature'] if 'temperature' in lookup['inputs'] else lookup['inputs']['CarcassTemperature']
    weights=patch_weights(absolute_pressure=inputs['absolute_pressure'],carcass_temperature=temperature,
                          angular_velocity=force_omega,runtime=runtime)
    rows=[];skipped_contacts=[];sum_patch=0.;sum_normal=0.
    for contact in state['contacts']:
        m=contact['material_index']
        geometry=prepare_contact_geometry(axis_a=state['axis_a'],axis_b=state['axis_b'],axis_c=state['axis_c'],ring_center=state['ring_center'],
            normal=contact['normal'],plane_constant=contact['plane_constant'],geometry_cell=contact['geometry_cell'],
            profile_float4=profile_from_runtime52(lookup['reconstructed'],m),material_thickness_68=contact['material_thickness_68'],
            remaining_thickness_30=contact['remaining_thickness_30'])
        if contact['packed_states']==0 and geometry.positive_depth_count==0:
            skipped_contacts.append(contact['pool_index'])
            continue
        for j in range(2):
            code=(contact['packed_states']>>(2*j))&3
            value=patch_half_load(depth=geometry.depths[j],state_code=code,tangent1=geometry.tangent1,angular_direction=geometry.directions[j],
                                 runtime=runtime,table=patch['material_tables'][m],weights=weights['weights'])
            normal=normal_contact_load(projected_point=geometry.projected_points[j],ring_center=state['ring_center'],angular_velocity=force_omega,
                linear_velocity=normal_inputs['linear_velocity'],tangent0=geometry.tangent0,normal=geometry.normal,tangent1=geometry.tangent1,
                patch_half_load=value['half_load'],runtime_1260=normal_inputs['runtime_1260'],material_220=state['material_coefficients'][m]['0x220'],state_code=code)
            sum_patch+=normal['diagnostic_12d8'];sum_normal+=normal['diagnostic_12e0']
            rows.append(dict(contact=contact['active_index'],pool_index=contact['pool_index'],bristle=j,state=code,material=m,
                             depth=geometry.depths[j],point=geometry.projected_points[j],patch=value,normal=normal))
    expected=post['patch_lookup']['diagnostics']
    return dict(artifacts=lookup['artifacts'],lookup_validation=lookup,inertia_update=inertia,contact_topology=topology,weights=weights,bristles=rows,
                skipped_contact_pool_indices=skipped_contacts,
                reconstructed={'0x12d8':sum_patch,'0x12e0':sum_normal},native=expected,
                errors={'0x12d8':sum_patch-expected['0x12d8'],'0x12e0':sum_normal-expected['0x12e0']},
                limitations=['Diagnostic pre-state reconstruction, not yet exact native force-phase reconstruction',
                             ('Missing captured inertia/momentum: this trace uses old angular velocity' if inertia is None else
                              'Force-phase angular velocity reconstructed from pre momentum/inertia and updated lookup'),
                             'Contact topology and plane changes across the step are reported; admission timing is not yet reconstructed',
                             'No post-step ring geometry/velocity is substituted and no fitted correction is applied'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('table','before','after'):parser.add_argument(name,type=Path)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    if args.out.exists():parser.error('Choose a new output path')
    report=compare(args.table,args.before,args.after)
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps({key:report[key] for key in ('reconstructed','native','errors')}))
