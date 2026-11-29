"""Decode hashed linked barriers; distinguish observations from conditional replay."""
import argparse
import json
import math
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from capture_runtime_linked_phases import validate_directory,atomic_json
from capture_runtime_force_phase import EpochMemory
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from runtime_rigid_ring import RigidRingState,_validate
from runtime_ring_frame import ring_frame_step


def analyze(directory):
    directory=Path(directory);manifest=json.loads((directory/'manifest.json').read_text())
    before=json.loads((directory/'before.json').read_text());runtime=manifest['configuration']['runtime']
    if manifest['source_sha256']!=EXPECTED_SOURCE or before['source_sha256']!=EXPECTED_SOURCE:
        raise ValueError('Native executable hash mismatch')
    if manifest['tgm_sha256']!=before['tgm_sha256'] or runtime!=before['runtime_contacts']['runtime']:
        raise ValueError('TGM/runtime mismatch')
    if manifest['configuration']['base']!=before['loaded_image_base']:raise ValueError('Image base mismatch')
    records,thread=validate_directory(directory,runtime)
    if records!=manifest['records'] or thread!=manifest['thread']:raise ValueError('Manifest raw hashes/phase records mismatch')
    base=int(runtime,16);epochs=[]
    for i,record in enumerate(records):
        m=json.loads((directory/f'{i:03d}-ranges.json').read_text());raw=(directory/f'{i:03d}.bin').read_bytes();memory=EpochMemory(m,raw)
        def ds(offset,n=1):return struct.unpack('<'+str(n)+'d',memory.read(base+offset,n*8,'named linked field'))
        state=RigidRingState(ds(0xe50,3),ds(0xe38,3),ds(0xea0,9),ds(0xf20,3),ds(0xef0,3),
                             ds(0xe68)[0],ds(0xf50,3),ds(0xf08,3),ds(0xe70,6),
                             struct.unpack('<I',memory.read(base+0xee8,4,'counter'))[0]);_validate(state)
        fields=dict(vars(state),mass=ds(0xe18)[0],force=ds(0xe20,3),torque=ds(0xf38,3),
                    gas_12b0_12f0=ds(0x12b0,9),sector_records=tuple(ds(0x400+j*0x60,12) for j in range(8)))
        for value in (fields['force'],fields['torque'],fields['gas_12b0_12f0'],*(fields['sector_records'])):
            if not all(map(math.isfinite,value)):raise ValueError('Nonfinite linked field')
        epochs.append(dict(record,state=state,fields=fields))
    def flattened(fields):
        out={}
        for key,value in fields.items():
            if key=='sector_records':
                for j,row in enumerate(value):
                    for k,x in enumerate(row):out[f'sector{j}_{k*8:02x}']=x
            elif isinstance(value,tuple):
                for j,x in enumerate(value):out[f'{key}[{j}]']=x
            else:out[key]=value
        return out
    deltas=[]
    for a,b in zip(epochs,epochs[1:]):
        av=flattened(a['fields']);bv=flattened(b['fields'])
        changes={k:dict(before=av[k],after=v,delta=v-av[k]) for k,v in bv.items() if v!=av[k]}
        deltas.append(dict(from_sequence=a['sequence'],to_sequence=b['sequence'],
                           transition=f"{a['phase']}.{a['edge']} -> {b['phase']}.{b['edge']}",changes=changes))
    enter=next(x for x in epochs if (x['phase'],x['edge'])==('frame','enter'))
    leave=next(x for x in epochs if (x['phase'],x['edge'])==('frame','leave'))
    dt=before['realtime_controller']['single_step_dt'];f=enter['fields']
    # Explicit conditional replay: this recorder did not capture argument7 or XMM dt.
    predicted=ring_frame_step(enter['state'],dt,f['force'],f['torque'],enabled=True,mass=f['mass'],
        sector_first_moments=tuple(row[4:7] for row in f['sector_records']),external_acceleration=(0.,0.,0.))
    pf=dict(vars(predicted.state),force=predicted.force,torque=predicted.torque)
    comparison={};total=exact=0
    for key,value in pf.items():
        a=value if isinstance(value,tuple) else (value,);native=leave['fields'][key]
        b=native if isinstance(native,tuple) else (native,)
        if len(a)!=len(b):raise ValueError('Comparison shape mismatch')
        errors=tuple(x-y for x,y in zip(a,b));total+=len(errors);exact+=sum(e==0 for e in errors)
        comparison[key]=dict(errors=errors,max_error=max(map(abs,errors)))
    return dict(directory=str(directory),source_sha256=EXPECTED_SOURCE,tgm_sha256=manifest['tgm_sha256'],
        records=records,transitions=deltas,conditional_frame_replay=dict(exact_scalars=exact,total_scalars=total,
        fields=comparison,dt_from_controller=dt,assumed_external_acceleration=[0.,0.,0.],
        scope='Conditional consistency, not independently captured acceleration/dt input parity'),
        unavailable_comparisons=dict(coupling='External body pointer/state, coefficients/multipliers and prior damping power absent',
          gas='Cp/volume tables, molar quantity, gamma inputs and old rotation epoch not all captured; cannot execute gas module independently'),
        limitations=['Named persistent fields only; identical bytes do not imply no contact-pool changes',
                     'No new process access; all raw bytes immutable and bound to stored manifest'])


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();r=analyze(a.directory);atomic_json(a.output,r)
    print(json.dumps(dict(transitions=[dict(transition=x['transition'],changed=len(x['changes'])) for x in r['transitions']],
                         conditional_frame_replay={k:v for k,v in r['conditional_frame_replay'].items() if k!='fields'}),indent=2))
