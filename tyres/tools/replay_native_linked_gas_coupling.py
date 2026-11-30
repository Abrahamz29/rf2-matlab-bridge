"""Minimal connected gas/coupling replay from same-invocation raw barriers."""
import argparse
from dataclasses import asdict
import json
import math
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from analyze_native_linked_phases import analyze
from capture_runtime_force_phase import EpochMemory
from capture_runtime_linked_phases import atomic_json
from rf2_linked_replay_schema import validate_replay_inputs
from runtime_gas_pressure import PreparedGasCp,update_gas_pressure
from gas_state import GasState
from lookup_runtime import Axis,interpolate_coefficients
from runtime_ring_coupling import CoupledBody,ring_body_coupling


def compare(directory, *, source_cp=None, source_gas_factor=None):
    directory=Path(directory);base_report=analyze(directory)
    manifest=json.loads((directory/'manifest.json').read_text());before=json.loads((directory/'before.json').read_text())
    runtime=manifest['configuration']['runtime'];r=int(runtime,16)
    extra=validate_replay_inputs(directory,runtime,manifest['thread'],before['realtime_controller']['single_step_dt'])
    # Bind independently decoded supplementary bytes to successful capture manifest.
    if json.dumps(extra,sort_keys=True)!=json.dumps(manifest['replay_inputs'],sort_keys=True):
        raise ValueError('Replay inputs differ from capture manifest')
    def epoch(phase,edge):
        row=next(x for x in manifest['records'] if (x['phase'],x['edge'])==(phase,edge));i=row['sequence']
        memory=EpochMemory(json.loads((directory/f'{i:03d}-ranges.json').read_text()),(directory/f'{i:03d}.bin').read_bytes())
        def d(off,n=1):
            v=struct.unpack('<'+str(n)+'d',memory.read(r+off,n*8,'linked replay'))
            if not all(map(math.isfinite,v)):raise ValueError('Nonfinite epoch value')
            return v
        return d
    initial=epoch('caller','enter');g=epoch('gas','enter');gn=epoch('gas','leave')
    inputs=extra['decoded']['gas_enter'];prepared=inputs['volume'];axes=[]
    for axis in prepared['axes']:
        records=axis['records']
        if any(a[1]!=1./(b[0]-a[0]) for a,b in zip(records,records[1:])):
            raise ValueError('Captured axis inverse incompatible with existing interpolator')
        axes.append(Axis(tuple(x[0] for x in records),*axis['boundary_policy']))
    cp_axis = inputs['cp_axis'] if source_cp is None else source_cp['axis']
    cp_values = inputs['cp_values'] if source_cp is None else source_cp['values']
    cp=PreparedGasCp(cp_axis,cp_values,inputs['cp_policy'])
    omega=initial(0xef0,3);rotation=(omega[0]*omega[0]+omega[1]*omega[1])+omega[2]*omega[2]
    gas_factor = inputs['gas_factor'] if source_gas_factor is None else source_gas_factor
    gas=update_gas_pressure(GasState(g(0x12b0)[0],g(0x12b8)[0],g(0x12c0)[0],g(0x12c8)[0]),
        thermal_enabled=inputs['thermal_enabled'],cp=cp,gas_factor_1268=gas_factor,
        carcass_temperature=g(0x12d0)[0],rotation_squared=rotation,contact_normal_load=g(0x12d8)[0],
        volume_coefficients=lambda p,t,w:interpolate_coefficients(prepared['table'],axes,(p,t,w)))
    gas_values=dict(volume=(gas.state.volume_m3,gn(0x12b0)[0]),
                    temperature=(gas.state.temperature_k,gn(0x12c0)[0]),
                    pressure=(gas.state.absolute_pressure_pa,gn(0x12c8)[0]))
    gas_errors={key:actual-native for key,(actual,native) in gas_values.items()}
    gas_bitwise={key:struct.pack('<d',actual)==struct.pack('<d',native)
                 for key,(actual,native) in gas_values.items()}
    c=epoch('coupling','enter');cn=epoch('coupling','leave')
    def ring(d):return CoupledBody(d(0xe50,3),d(0xe38,3),d(0xea0,9),d(0xef0,3),d(0xe20,3),d(0xf38,3))
    ci=extra['decoded']['coupling_enter'];co=extra['decoded']['coupling_leave']
    body=None if ci['body'] is None else CoupledBody(**ci['body'])
    result=ring_body_coupling(ring(c),body,dt=extra['native_dt']['value'],coefficients12=ci['coefficients12'],
        stiffness6=ci['stiffness6'],damping6=ci['damping6'],sector_heat=tuple(c(0x458+j*0x60)[0] for j in range(8)),
        previous_damping_power=ci['damping_power'])
    expected=dict(ring=asdict(ring(cn)),body=co['body'],sector_heat=tuple(cn(0x458+j*0x60)[0] for j in range(8)),damping_power=co['damping_power'])
    actual=dict(ring=asdict(result.ring),body=None if result.body is None else asdict(result.body),
                sector_heat=result.sector_heat,damping_power=result.damping_power)
    errors={}
    def compare_values(a,b,path):
        if isinstance(a,dict):
            if set(a)!=set(b):raise ValueError('Comparison key mismatch')
            for k in a:compare_values(a[k],b[k],path+'.'+k)
        elif isinstance(a,(tuple,list)):
            if len(a)!=len(b):raise ValueError('Comparison length mismatch')
            for i,(x,y) in enumerate(zip(a,b)):compare_values(x,y,path+f'[{i}]')
        elif a is None:
            if b is not None:raise ValueError('Null body mismatch')
        else:
            if not math.isfinite(a) or not math.isfinite(b):raise ValueError('Nonfinite comparison')
            errors[path]=dict(predicted=a,native=b,error=a-b,
                              bitwise_equal=struct.pack('<d',a)==struct.pack('<d',b))
    compare_values(actual,expected,'coupling')
    divergent=[dict(field=k,**v) for k,v in errors.items() if not v['bitwise_equal']]
    # Gas does not modify the rigid inputs consumed by coupling. Verify the link.
    gas_to_coupling_equal=asdict(ring(gn))==asdict(ring(c))
    if not gas_to_coupling_equal:raise ValueError('Unexpected rigid mutation between gas and coupling')
    return dict(directory=str(directory),source_sha256=manifest['source_sha256'],tgm_sha256=manifest['tgm_sha256'],
        records=manifest['records'],replay_input_records=extra['records'],native_dt=extra['native_dt']['value'],
        gas=dict(errors=gas_errors,exact_fields=sum(gas_bitwise.values()),bitwise_equal=gas_bitwise,result=asdict(gas)),
        coupling=dict(nonnull_body=body is not None,exact_scalars=sum(v['bitwise_equal'] for v in errors.values()),
                      total_scalars=len(errors),first_divergence=divergent[0] if divergent else None,fields=errors),
        gas_to_coupling_rigid_continuity=gas_to_coupling_equal,
        limitations=['Native inputs from one invocation, not a source-only initial-condition simulation',
                     'General gas power and coupling acos/sin use host math; branch/first divergence reported',
                     'Contact/sector production before gas remains captured input for this minimal replay'])


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();r=compare(a.directory);atomic_json(a.output,r)
    print(json.dumps(dict(gas_errors=r['gas']['errors'],coupling={k:v for k,v in r['coupling'].items() if k!='fields'}),indent=2))
