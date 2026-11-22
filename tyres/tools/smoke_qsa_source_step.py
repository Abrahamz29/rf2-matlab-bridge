"""TGM source initialization → prepared bulk/links → one offline full-state step."""
import argparse
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from tgm_input import load_tgm
from qsa_source_init import initialize_source
from qsa_geometry import geometry_from_tgm
from qsa_material import MaterialTable
from tyres.reconstruction.qsa_initialization import bulk_cells
from tyres.reconstruction.qsa_bulk import initialize_hex
from tyres.reconstruction.qsa_force_assembly import PreparedBulkCell,group_bulk_cells,assemble_forces
from tyres.reconstruction.qsa_step import StepState,GasSettings,nonaxisymmetric_step
from tyres.reconstruction.qsa_air_volume import air_volume


def validate_settings(settings):
    required=set('carcass_temperature_k anchor_stiffness plane_stiffness plane_normal plane_offset outer_pressure_pa gas tension_fraction compression_fraction transition_blend target_x target_z angular_speed_rad_s rotational_blend selected_force selected_torque reference_geometry patch_force width_parameter ramp step_counter damping step_factor time_scale_s auto_damping goal_load_n'.split())
    if set(settings)!=required:raise ValueError('Settings keys differ: missing='+str(sorted(required-set(settings)))+', extra='+str(sorted(set(settings)-required)))
    for key in ('reference_geometry','auto_damping'):
        if not isinstance(settings[key],bool):raise ValueError(key+' must be boolean')
    for key,n in (('plane_normal',3),('selected_force',3),('selected_torque',3),('patch_force',2)):
        if len(settings[key])!=n or not all(math.isfinite(x) for x in settings[key]):raise ValueError(key+' has invalid vector')
    excluded={'anchor_stiffness','plane_stiffness','gas','plane_normal','selected_force','selected_torque','patch_force','reference_geometry','auto_damping'}
    if any(not math.isfinite(settings[key]) for key in required-excluded):raise ValueError('Finite scalar settings required')
    if not isinstance(settings['step_counter'],int) or not 0<=settings['step_counter']<=0xffffffff:raise ValueError('uint32 step_counter required')
    if not 0<=settings['ramp']<=1 or settings['step_factor']<0 or settings['time_scale_s']<0:raise ValueError('Invalid ramp/time inputs')
    gas=settings['gas']
    if set(gas)!={'fixed_pressure','pressure_pa','moles','temperature_k','rim_volume'} or not isinstance(gas['fixed_pressure'],bool):raise ValueError('Explicit gas settings required')
    if any(not math.isfinite(value) for key,value in gas.items() if key!='fixed_pressure'):raise ValueError('Finite gas settings required')


def _profile_coefficients(value,count,name):
    result=(float(value),)*count if isinstance(value,(int,float)) else tuple(map(float,value))
    if len(result)!=count or any(not math.isfinite(v) or v<0 for v in result):
        raise ValueError(name+' requires nonnegative finite scalar or one value per profile')
    return result


def run_smoke(tgm,settings):
    validate_settings(settings)
    model=load_tgm(tgm).require_valid()
    if settings['carcass_temperature_k']!=298.15:
        raise NotImplementedError('Source smoke currently admits reference temperature298.15 only')
    source=initialize_source(model,temperature=298.15)
    geometry=geometry_from_tgm(model);inner=tuple(p.inner for p in geometry);outer=tuple(p.outer for p in geometry)
    p=source['positions'];m=source['masses'];sections=source['sections'];layers=source['layers'];count=len(inner)
    if any(not math.isfinite(v) or v<=0 for v in m):raise ValueError('Source initializer produced invalid masses')
    material=[];anchors=[]
    for node in model.nodes:
        table=MaterialTable([f.values for f in node.fields if f.key=='BulkMaterial'])
        if table.axis is None:raise ValueError('Explicit bulk material required')
        material.append(table.sample(298.15).values)
        ring=[f.values for f in node.fields if f.key=='RingAndRim']
        if len(ring)!=1 or len(ring[0])!=2:raise ValueError('Exactly one explicit RingAndRim pair required')
        anchors.append(ring[0][1])
    if settings['anchor_stiffness']!='source_ring_and_rim':
        anchors=_profile_coefficients(settings['anchor_stiffness'],count,'anchor_stiffness')
    prepared=[]
    for ids in bulk_cells(profile_count=count,section_count=sections,layer_count=layers):
        profile=ids[0]%count;a,b=material[profile:profile+2];cp=tuple(p[i] for i in ids)
        records=initialize_hex(cp,(a[1]+b[1])*.5,(a[2]+b[2])*.5,1.)
        prepared.append(PreparedBulkCell(ids,cp,1.,records))
    groups=group_bulk_cells(prepared,profile_count=count,layers=layers,sections=sections)
    links=[]
    for profile in range(count):
        row=[]
        for direction in range(4):
            link=source['links'].get((profile,direction))
            row.append(None if link is None else dict(rest_length=link.rest_length_a,
                tension_stiffness=link.tension_stiffness,compression_stiffness=link.compression_stiffness,
                damping=link.damping,bypass_transition=link.bypass_transition,
                tension_fraction=settings['tension_fraction'],compression_fraction=settings['compression_fraction'],
                blend=settings['transition_blend']))
        links.append(tuple(row))
    normal=tuple(settings['plane_normal']);offset=settings['plane_offset']
    if settings['plane_stiffness'] is None:
        if any(offset-((point[1]*normal[1]+point[0]*normal[0])+point[2]*normal[2])>0 for point in p):
            raise ValueError('Contact requires explicit plane stiffness; absent coefficient only allowed on inactive branch')
        plane=(0.,)*count
    else:plane=_profile_coefficients(settings['plane_stiffness'],count,'plane_stiffness')
    gas=GasSettings(**settings['gas'])
    volume=air_volume(p,[point[0] for point in inner],section_count=sections,layer_count=layers,rim_volume=gas.rim_volume)
    if not gas.fixed_pressure and volume.volume<=0.:raise ValueError('Positive gas volume required')
    pressure=gas.pressure_pa if gas.fixed_pressure else (gas.moles*8.31447215*gas.temperature_k)/volume.volume
    inputs=dict(inner_geometry=inner,outer_geometry=outer,layers=layers,sections=sections,
                link_coefficients=links,anchor_stiffness=anchors,plane_stiffness=plane,plane_normal=normal,
                outer_pressure=settings['outer_pressure_pa'],target_x=settings['target_x'],target_z=settings['target_z'],
                angular_speed=settings['angular_speed_rad_s'],rotational_blend=settings['rotational_blend'],
                selected_force=tuple(settings['selected_force']),selected_torque=tuple(settings['selected_torque']),
                reference_geometry=settings['reference_geometry'])
    velocities=((0.,0.,0.),)*len(p)
    # Native initial snapshot already has assembled force. Prepare that history
    # explicitly; starting from arbitrary zero force would alter the correction.
    bootstrap=assemble_forces(p,velocities,m,bulk_groups=groups,plane_offset=offset,
        patch_force=tuple(settings['patch_force']),width_parameter=settings['width_parameter'],
        inner_pressure=pressure,refresh_rotations=False,capture_stages=False,**inputs)
    state=StepState(p,velocities,bootstrap.forces,m,bootstrap.bulk_groups,settings['ramp'],settings['step_counter'],
                    settings['damping'],offset,bootstrap.feedback.patch_force,bootstrap.feedback.width_parameter)
    result=nonaxisymmetric_step(state,assembly_inputs=inputs,gas=gas,step_factor=settings['step_factor'],
                                time_scale=settings['time_scale_s'],auto_damping=settings['auto_damping'],
                                goal_load=settings['goal_load_n'],capture_stages=False)
    final=result.state
    arrays=(*final.positions,*final.velocities,*final.forces)
    if any(not math.isfinite(v) for row in arrays for v in row):raise ValueError('Nonfinite offline step result')
    def sequential_sum(values):
        value=0.
        for x in values:value=value+x
        return value
    resultant=tuple(sequential_sum(row[c] for row in final.forces) for c in range(3))
    momentum=tuple(sequential_sum(mass*row[c] for mass,row in zip(m,final.velocities)) for c in range(3))
    expected=tuple(sequential_sum((f[c]+(f[c]-old[c])*.1)*result.effective_dt
                                  for f,old in zip(final.forces,state.forces)) for c in range(3))
    return {'schema_version':1,'status':'offline_single_step_smoke','source':str(Path(tgm).resolve()),
            'source_sha256':model.sha256,'settings':settings,'profile_nodes':count,'layers':layers,'sections':sections,
            'state_nodes':len(p),'bulk_cells':len(prepared),'mass_kg':sequential_sum(m),
            'initial_air_volume_m3':volume.volume,'pressure_pa':result.pressure_pa,'effective_dt_s':result.effective_dt,
            'next_step_counter':final.step_counter,'rotation_refreshed':result.refresh_rotations,'ramp':final.ramp,
            'damping':final.damping,'plane_offset':final.plane_offset,'measured_contact_load_n':result.measured_contact_load,
            'force_resultant_n':resultant,'momentum_kg_m_s':momentum,'predicted_impulse_kg_m_s':expected,
            'momentum_balance_error':tuple(a-b for a,b in zip(momentum,expected)),
            'max_force_n':max(math.sqrt(sum(v*v for v in row)) for row in final.forces),
            'max_displacement_m':max(math.sqrt(sum((a-b)**2 for a,b in zip(row,old))) for row,old in zip(final.positions,p)),
            'finite':True,'source_initialization':True,'native_snapshot_inputs':False,
            'limitations':['Reference temperature298.15 only; initial thermal scale1',
                           'One non-axisymmetric step; no equilibrium or native trajectory parity claim',
                           'Explicit controls are experiment inputs, not inferred native defaults',
                           'Plane stiffness must be explicit for active contact; null is admitted only before noncontact step',
                           'Inverted tetrahedron RSQRTSS fallback remains unsupported']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tgm',type=Path);parser.add_argument('--settings',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.resolve() in (args.tgm.resolve(),args.settings.resolve()):parser.error('Output must differ from inputs')
    raw=args.settings.read_bytes();settings=json.loads(raw)
    result=run_smoke(args.tgm,settings);result['settings_sha256']=hashlib.sha256(raw).hexdigest()
    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({key:result[key] for key in ('state_nodes','bulk_cells','mass_kg','effective_dt_s','max_force_n','max_displacement_m','finite')},indent=2))


if __name__=='__main__':main()
