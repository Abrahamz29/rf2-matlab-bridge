"""Offline impulse/drift comparison for the four scoped native epochs."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_rigid_ring import RigidRingState,impulse_step,drift_step,_validate
from capture_rigid_ring_phase import decode_epoch
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE


def compare(directory):
    directory=Path(directory);names=('impulse_enter','impulse_leave','drift_enter','drift_leave')
    records={n:decode_epoch(json.loads((directory/(n+'-ranges.json')).read_text()),(directory/(n+'.bin')).read_bytes()) for n in names}
    before=json.loads((directory/'before.json').read_text());manifest=json.loads((directory/'manifest.json').read_text())
    if manifest['source_sha256']!=EXPECTED_SOURCE or before['source_sha256']!=EXPECTED_SOURCE:
        raise ValueError('Native source hash mismatch')
    if manifest['tgm_sha256']!=before['tgm_sha256']:raise ValueError('TGM identity mismatch')
    body=hex(int(before['runtime_contacts']['runtime'],16)+0xe10)
    if manifest['configuration']['body']!=body or any(r['body']!=body for r in records.values()):raise ValueError('Runtime body mismatch')
    dt=json.loads((directory/'dt.json').read_text())['value']
    if not math.isfinite(dt) or dt<=0 or dt!=manifest['configuration']['expected_dt'] or dt!=before['realtime_controller']['single_step_dt']:
        raise ValueError('Observed dt binding mismatch')
    if dt!=manifest['dt_observation']['value']:raise ValueError('Manifest dt mismatch')
    if len({r['body'] for r in records.values()})!=1:raise ValueError('Body identity mismatch')
    hashes={}
    for name,r in records.items():
        if r['phase']!=name:raise ValueError('Phase identity mismatch')
        digest=hashlib.sha256((directory/(name+'.bin')).read_bytes()).hexdigest()
        capture_metadata=json.loads((directory/(name+'.json')).read_text())
        if digest!=capture_metadata['raw_sha256']:raise ValueError('Raw epoch hash mismatch')
        hashes[name]=digest
    def state(record):
        value=RigidRingState(**{k:tuple(v) if isinstance(v,(list,tuple)) else v for k,v in record['state'].items()})
        _validate(value);return value
    for record in records.values():state(record)
    before=records['impulse_enter'];impulse=impulse_step(state(before),dt,before['force'],before['torque'])
    drift=drift_step(state(records['drift_enter']),dt)
    result={}
    for phase,predicted in (('impulse_leave',impulse),('drift_leave',drift)):
        expected=records[phase]['state'];fields={};exact=total=0
        for name,value in vars(predicted).items():
            want=expected[name];a=value if isinstance(value,tuple) else (value,);b=want if isinstance(want,(list,tuple)) else (want,)
            if len(a)!=len(b):raise ValueError('State field length mismatch')
            errors=[x-y for x,y in zip(a,b)]
            fields[name]=dict(predicted=a,native=b,errors=errors,max_error=max(map(abs,errors)))
            total+=len(errors);exact+=sum(e==0 for e in errors)
        result[phase]=dict(fields=fields,exact_scalars=exact,total_scalars=total,
                          max_error=max(f['max_error'] for f in fields.values()))
    continuity=records['impulse_leave']['state']==records['drift_enter']['state']
    accumulators={name:dict(force_unchanged=records[name]['force']==records[name.replace('leave','enter')]['force'],
                            torque_unchanged=records[name]['torque']==records[name.replace('leave','enter')]['torque'])
                  for name in ('impulse_leave','drift_leave')}
    return dict(directory=str(directory),dt=dt,raw_sha256=hashes,impulse_to_drift_state_continuity=continuity,
                phases=result,accumulators=accumulators,
                limitations=['Isolated native impulse and drift phases, not full caller frame correction',
                             'Impulse dt equality follows the proven caller; drift dt observed from native stack spill',
                             'General-angle trig defaults to host math; this capture only validates the observed branch'])


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args()
    if a.output.exists():raise ValueError('Choose a fresh comparison output')
    r=compare(a.directory);a.output.write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps({k:v for k,v in r.items() if k!='phases'},indent=2))
    for name,phase in r['phases'].items():print(name,phase['exact_scalars'],phase['total_scalars'],phase['max_error'])
