"""Compare sector heat plus9894d0 using a captured intermediate patch-load sum."""
from pathlib import Path
import argparse
from dataclasses import asdict
import hashlib
import json
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from compare_native_sector_thermal import compare as compare_sector
from tyres.reconstruction.runtime_gas_pressure import PreparedGasCp,update_gas_pressure
from tyres.reconstruction.gas_state import GasState
from tyres.reconstruction.lookup_runtime import Axis,interpolate_coefficients
from tyres.reconstruction.runtime_thermal_schedule import thermal_sector_schedule


def compare(before_path,after_path,source_table_path):
    before_path,after_path,source_table_path=map(Path,(before_path,after_path,source_table_path))
    before,after,source=[json.loads(p.read_bytes()) for p in (before_path,after_path,source_table_path)]
    for key in ('pid','source_sha256','tgm_sha256','controller'):
        if before[key]!=after[key]:raise ValueError('Snapshot identity changed')
    for key in ('test_mode','pending_single_step','sample_rate','single_step_dt','time_multiplier'):
        if before['realtime_controller'][key]!=after['realtime_controller'][key]:
            raise ValueError('Single-step controller changed: '+key)
    if before['realtime_controller']['elapsed_accumulator']+before['realtime_controller']['single_step_dt']!=after['realtime_controller']['elapsed_accumulator']:
        raise ValueError('Elapsed accumulator did not advance exactly one step')
    if source['source_sha256']!=before['tgm_sha256']:raise ValueError('Source table identity mismatch')
    rb,ra=before['runtime_contacts'],after['runtime_contacts']
    sb,sa=rb['sector_thermal_inputs'],ra['sector_thermal_inputs']
    for key in ('thermal_enabled','wear_enabled'):
        if rb['thermal_inputs'][key]!=ra['thermal_inputs'][key]:raise ValueError('Thermal flags changed')
    control=before['realtime_controller']
    if control['test_mode']>-2 or control['pending_single_step']!=0 or control['single_step_dt']!=1./control['sample_rate']:
        raise ValueError('Expected idle normal-mode single step')
    schedule=thermal_sector_schedule(rb['thermal_inputs']['sector_phase'],control['single_step_dt'],rb['thermal_inputs']['sector_cells'])
    if schedule['final_phase']!=ra['thermal_inputs']['sector_phase']:raise ValueError('Unexpected thermal phase')
    if schedule['selected_sectors']:
        sector=compare_sector(before_path,after_path)
    else:
        sector=dict(exact_temperatures=0,gas_preparation=dict(predicted_precontact_temperature=sb['runtime_fields']['0x12c0']))
    prepared=sb['volume_lookup']
    if prepared!=sa['volume_lookup']:raise ValueError('Prepared volume lookup changed across step')
    axes=[]
    for axis in prepared['axes']:
        records=axis['records']
        if any(a[1]!=1./(b[0]-a[0]) for a,b in zip(records,records[1:])):
            raise ValueError('Stored inverse differs from existing Axis implementation')
        axes.append(Axis(tuple(row[0] for row in records),*axis['boundary_policy']))
    if [list(a.values) for a in axes]!=[source['axes'][name] for name in ('GaugePressure','CarcassTemperature','RotationSquared')]:
        raise ValueError('Source/native lookup axes differ')
    native_table=prepared['table'];source_table=source['table']
    if len(native_table)!=len(source_table):raise ValueError('Source/native lookup row counts differ')
    volume_errors=[a-b for n,s in zip(native_table,source_table) for a,b in zip(n[8:12],s[8:12])]
    if any(volume_errors):raise ValueError('Source/native prepared volume coefficients differ')
    fields=sb['runtime_fields'];native=sa['runtime_fields'];spring=rb['spring_inputs']
    temperature=spring['segment_temperatures'][0]
    for value in spring['segment_temperatures'][1:]:temperature=temperature+value
    temperature*=spring['temperature_scale']
    if temperature!=ra['spring_inputs']['stored_carcass_temperature']:raise ValueError('Carcass temperature epoch mismatch')
    omega=spring['angular_velocity'];rotation_squared=(omega[0]*omega[0]+omega[1]*omega[1])+omega[2]*omega[2]
    cp=PreparedGasCp(tuple(map(tuple,sb['gas_cp_axis'])),tuple(sb['gas_cp_values']),tuple(sb['gas_cp_boundary_policy']))
    coefficients_seen=[]
    def volume(p,t,r):
        values=interpolate_coefficients(source_table,axes,(p,t,r))
        coefficients_seen.append(dict(gauge_pressure=p,carcass_temperature=t,rotation_squared=r,coefficients=values))
        return values
    state=GasState(fields['0x12b0'],fields['0x12b8'],sector['gas_preparation']['predicted_precontact_temperature'],fields['0x12c8'])
    # This sum is captured after contact processing. Its producer is independently
    # reconstructed but contact topology is not yet a closed end-to-end oracle.
    normal_load=ra['patch_lookup']['diagnostics']['0x12d8']
    result=update_gas_pressure(state,thermal_enabled=rb['thermal_inputs']['thermal_enabled'],cp=cp,
        gas_factor_1268=fields['0x1268'],carcass_temperature=temperature,rotation_squared=rotation_squared,
        contact_normal_load=normal_load,volume_coefficients=volume)
    errors=dict(volume_m3=result.state.volume_m3-native['0x12b0'],
                temperature_k=result.state.temperature_k-native['0x12c0'],
                absolute_pressure_pa=result.state.absolute_pressure_pa-native['0x12c8'])
    return dict(artifacts=[dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in (before_path,after_path,source_table_path)],
                source_volume_values_verified=len(volume_errors),sector_temperatures_exact=sector['exact_temperatures'],
                captured_intermediate_normal_load=normal_load,inputs=asdict(state),result=asdict(result),
                coefficients_seen=coefficients_seen,errors=errors,exact_fields=sum(v==0 for v in errors.values()),
                limitations=['Contact-normal load is a captured intermediate, not an end-to-end source-only input',
                             'At most one selected sector, fixed four pressure corrections, one captured step',
                             'CRT fallback uses host math.pow; branch traces identify whether it was used'])


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('before','after','source_table'):ap.add_argument(name,type=Path)
    ap.add_argument('--out',type=Path,required=True);args=ap.parse_args()
    if args.out.exists():ap.error('Choose a new report path')
    report=compare(args.before,args.after,args.source_table)
    args.out.write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
    print(json.dumps({key:report[key] for key in ('source_volume_values_verified','sector_temperatures_exact','errors','exact_fields')}))
