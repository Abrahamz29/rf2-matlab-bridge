"""Offline full caller-tail comparison, freshly decoded bounded native bytes."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from capture_ring_frame_phase import decode_epoch,PHASES
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from runtime_rigid_ring import RigidRingState,_validate
from runtime_ring_frame import ring_frame_step


def compare(directory):
    directory=Path(directory)
    def read(name):return json.loads((directory/name).read_text())
    manifest=read('manifest.json');before=read('before.json');config=manifest['configuration']
    if manifest['source_sha256']!=EXPECTED_SOURCE or before['source_sha256']!=EXPECTED_SOURCE:
        raise ValueError('Native source hash mismatch')
    if manifest['tgm_sha256']!=before['tgm_sha256']:raise ValueError('TGM identity mismatch')
    runtime=before['runtime_contacts']['runtime'];body=hex(int(runtime,16)+0xe10)
    if config['runtime']!=runtime or config['body']!=body:raise ValueError('Runtime binding mismatch')
    image=int(before['loaded_image_base'],16)
    for key,offset in (('enter',0x9acd39),('leave',0x9ad088),('drift_dt',0xab37fe)):
        if int(config[key],16)!=image+offset:raise ValueError('Hook address binding mismatch')
    controller=before['realtime_controller'];dt=read('dt.json')['value']
    if controller['test_mode']>-2 or controller['pending_single_step']!=0 or controller['sample_rate']<=0:
        raise ValueError('Idle single-step controller required')
    if not math.isfinite(dt) or dt<=0 or not dt==config['expected_dt']==manifest['dt_observation']['value']==controller['single_step_dt']==1./controller['sample_rate']:
        raise ValueError('Native dt binding mismatch')
    records={};metadata={};hashes={}
    for phase in PHASES:
        m=read(phase+'-ranges.json');raw=(directory/(phase+'.bin')).read_bytes()
        digest=hashlib.sha256(raw).hexdigest()
        if digest!=manifest['raw_sha256'][phase]:raise ValueError('Raw epoch hash mismatch')
        if m['phase']!=phase or m['runtime']!=runtime or m['body']!=body:raise ValueError('Epoch identity mismatch')
        records[phase]=decode_epoch(m,raw);metadata[phase]=m;hashes[phase]=digest
    a,b=(records[p] for p in PHASES)
    for key in ('frame','acceleration'):
        if metadata[PHASES[0]][key]!=metadata[PHASES[1]][key]:raise ValueError('Caller pointer identity changed')
    for key in ('mass','enabled','sector_first_moments','external_acceleration'):
        if a[key]!=b[key]:raise ValueError('Caller input changed during tail: '+key)
    def state(record):
        s=RigidRingState(**{k:tuple(v) if isinstance(v,(list,tuple)) else v for k,v in record['state'].items()})
        _validate(s);return s
    start=state(a);state(b)
    result=ring_frame_step(start,dt,a['force'],a['torque'],enabled=a['enabled'],mass=a['mass'],
                           sector_first_moments=a['sector_first_moments'],external_acceleration=a['external_acceleration'])
    predicted=dict(vars(result.state),force=result.force,torque=result.torque)
    expected=dict(b['state'],force=b['force'],torque=b['torque'])
    fields={};exact=total=0
    for key,value in predicted.items():
        p=value if isinstance(value,tuple) else (value,)
        n=expected[key] if isinstance(expected[key],(list,tuple)) else (expected[key],)
        if len(p)!=len(n) or not all(map(math.isfinite,(*p,*n))):raise ValueError('Invalid comparison shape/value')
        errors=tuple(x-y for x,y in zip(p,n));total+=len(errors);exact+=sum(e==0 for e in errors)
        fields[key]=dict(predicted=p,native=n,errors=errors,max_error=max(map(abs,errors)))
    return dict(directory=str(directory),source_sha256=EXPECTED_SOURCE,tgm_sha256=manifest['tgm_sha256'],
                raw_sha256=hashes,dt=dt,exact_scalars=exact,total_scalars=total,
                max_error=max(f['max_error'] for f in fields.values()),fields=fields,
                local_mass_offset=result.local_mass_offset,old_world_offset=result.old_world_offset,
                new_world_offset=result.new_world_offset,external_acceleration=a['external_acceleration'],
                limitations=['Enabled caller tail only, after coupling; upstream preparation is captured input',
                             'One observed branch; general-angle native CRT and other trajectories not validated'])


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args()
    if a.output.exists():raise ValueError('Choose a fresh comparison output')
    r=compare(a.directory);a.output.write_text(json.dumps(r,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in r.items() if k!='fields'},indent=2))
