"""Compare selected-sector thermal outputs away from later contact mutations."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import sys
from bisect import bisect_right
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from runtime_heat_wear import DepthState
from runtime_sector_thermal import update_sector_thermal
from runtime_thermal_schedule import thermal_sector_schedule


def compare(before_path,after_path,*,source=None):
    paths=list(map(Path,(before_path,after_path)))
    before,after=[json.loads(p.read_text()) for p in paths]
    for key in ('pid','source_sha256','tgm_sha256','controller'):
        if before[key]!=after[key]:raise ValueError('Pair identity mismatch: '+key)
    rb,ra=before['runtime_contacts'],after['runtime_contacts']
    for key in ('thermal_enabled','wear_enabled'):
        if rb['thermal_inputs'][key]!=ra['thermal_inputs'][key]:raise ValueError('Changed '+key)
    for key in ('sample_rate','single_step_dt','test_mode','pending_single_step'):
        if before['realtime_controller'][key]!=after['realtime_controller'][key]:raise ValueError('Controller changed '+key)
    control=before['realtime_controller']
    if control['test_mode']>-2 or control['pending_single_step']!=0 or control['sample_rate']<=0:
        raise ValueError('Idle normal-mode one-step controller required')
    if control['single_step_dt']!=1./control['sample_rate']:raise ValueError('Single-step dt mismatch')
    sb,sa=rb['sector_thermal_inputs'],ra['sector_thermal_inputs']
    dt=before['realtime_controller']['single_step_dt']
    schedule=thermal_sector_schedule(rb['thermal_inputs']['sector_phase'],dt,[s['cells'] for s in sb['sectors']])
    if schedule['final_phase']!=ra['thermal_inputs']['sector_phase']:raise ValueError('Not the expected one-step phase')
    if len(schedule['selected_sectors'])!=1:raise ValueError('Comparator currently requires one selected sector')
    sector=schedule['selected_sectors'][0];cells=sb['sectors'][sector]['cells']
    grid={(s['angular_cell'],s['material_index']):s for s in sb['states']}
    actual={(s['angular_cell'],s['material_index']):s for s in sa['states']}
    if len(sb['states'])!=648 or len(sa['states'])!=648 or len(grid)!=648 or len(actual)!=648:
        raise ValueError('Unique full648 state grid required')
    expected_keys={(c,m) for c in range(72) for m in range(9)}
    if set(grid)!=expected_keys or set(actual)!=expected_keys:raise ValueError('Invalid grid coordinate')
    selected=[[grid[(c,m)] for m in range(9)] for c in cells]
    states=tuple(tuple(DepthState(tuple(s['temperatures']),s['thickness_30'],s['reciprocal_38'],tuple(s['coefficients_40_58'])) for s in row) for row in selected)
    materials=[{k.removeprefix('0x'):v for k,v in mat.items()} for mat in sb['materials']]
    source_coverage=None
    if source is not None:
        from tyres.reconstruction.tgm_input import load_tgm
        from tyres.reconstruction.runtime_source_thermal import source_thermal_materials
        from tyres.reconstruction.runtime_source_sector_couplings import overlay_source_sector_couplings
        model=load_tgm(source)
        if model.sha256!=before['tgm_sha256']:raise ValueError('Source TGM identity mismatch')
        materials,source_coverage=overlay_source_sector_couplings(materials,source_thermal_materials(model))
    timers=[[row[m]['remaining_time_28'] for m in range(1,8)] for row in selected]
    histories=[[row[m]['degradation_coordinate_f0'] for m in range(1,8)] for row in selected]
    r=sb['runtime_fields'];omega=rb['spring_inputs']['angular_velocity']
    speed=math.sqrt((omega[0]*omega[0]+omega[1]*omega[1])+omega[2]*omega[2])
    # Native b3410 uses stored inverse steps, not a reconstructed division.
    axis=sb['gas_cp_axis'];values=sb['gas_cp_values'];policy=sb['gas_cp_boundary_policy']
    if not axis or len(axis)!=len(values) or len(policy)!=4 or any(len(row)!=2 for row in axis):
        raise ValueError('Captured Cp vector shape mismatch')
    if not all(math.isfinite(v) for row in axis for v in row) or not all(map(math.isfinite,values+policy)):
        raise ValueError('Nonfinite Cp table')
    if any(a[0]>=b[0] for a,b in zip(axis,axis[1:])):raise ValueError('Cp axis order')
    if len(axis)==1:cp=values[0];fraction=0.;index=0
    else:
        index=min(max(bisect_right([v[0] for v in axis],r['0x12c0'])-1,0),len(axis)-2)
        fraction=(r['0x12c0']-axis[index][0])*axis[index][1]
        if fraction<0:fraction=max(policy[1],policy[0]*fraction)
        elif fraction>1:fraction=min(policy[3],(fraction-1)*policy[2]+1.)
        cp=(values[index+1]-values[index])*fraction+values[index]
    factor=r['0x1268']/(cp*r['0x12b8'])
    result=update_sector_thermal(states,materials,remaining_times_28=timers,histories_f0=histories,
        thermal_enabled=rb['thermal_inputs']['thermal_enabled'],wear_enabled=rb['thermal_inputs']['wear_enabled'],
        sector_heat_58=sb['sectors'][sector]['fields'][8],gas_temperature=r['0x12c0'],gas_factor=factor,
        angular_speed=speed,radius_718=r['0x718'],emissivity_1250=r['0x1250'],
        history_origin_b58=r['0xb58'],history_rate_b60=r['0xb60'])
    # Conservative union excludes contacts present on either side of collision.
    active={(c['geometry_cell'],c['material_index']+1) for runtime in (rb,ra) for c in runtime['contacts']}
    rows=[]
    for i,cell in enumerate(cells):
        for m in range(9):
            if (cell,m) in active:continue
            native=actual[(cell,m)];predicted=result.states[i][m]
            errors=[a-b for a,b in zip(predicted.temperatures,native['temperatures'])]
            row=dict(cell=cell,material=m,temperature_errors=errors,exact_temperatures=sum(e==0 for e in errors),
                     max_temperature_error=max(map(abs,errors)))
            row['thickness_error']=predicted.thickness_30-native['thickness_30']
            row['reciprocal_error']=predicted.reciprocal_38-native['reciprocal_38']
            row['coefficient_errors']=[x-y for x,y in zip(predicted.coefficients_40_58,native['coefficients_40_58'])]
            if 1<=m<=7:
                row['timer_error']=result.remaining_times_28[i][m-1]-native['remaining_time_28']
                row['history_error']=result.histories_f0[i][m-1]-native['degradation_coordinate_f0']
            rows.append(row)
    if not rows:raise ValueError('No states independent of contact mutation')
    return dict(source_coverage=source_coverage,before=str(paths[0]),after=str(paths[1]),snapshot_sha256=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths],
                schedule=schedule,compared_states=len(rows),exact_temperatures=sum(r['exact_temperatures'] for r in rows),
                compared_temperatures=len(rows)*5,max_temperature_error=max(r['max_temperature_error'] for r in rows),
                weighted_temperature_error=result.weighted_temperature_50-sa['sectors'][sector]['fields'][7],rows=rows,
                gas_preparation=dict(cp=cp,index=index,fraction=fraction,factor=factor,
                                     predicted_precontact_temperature=result.gas_temperature_12c0),
                limitations=['Only one selected sector; active-contact union excluded from later989870 mutations',
                             'Gas output not compared: later9894d0 pressure-volume update mutates it',
                             'Removed mass/inertia and later sector58 accumulation not compared',
                             'Nearest-even float arithmetic and gradual underflow admitted'])


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('before');parser.add_argument('after');parser.add_argument('--output',required=True)
    parser.add_argument('--source',type=Path)
    args=parser.parse_args();report=compare(args.before,args.after,source=args.source)
    Path(args.output).write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k not in ('rows','limitations')},indent=2))
