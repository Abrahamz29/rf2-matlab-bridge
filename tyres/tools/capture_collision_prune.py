"""Capture/compare the initial98f150 contact-pruning stage, one invocation."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from capture_rf2_qsa_snapshot import capture,EXPECTED_SOURCE
from capture_runtime_force_phase import EpochMemory
from tyres.reconstruction.runtime_collision_prune import prune_collision_contacts


def decode(metadata,data):
    memory=EpochMemory(metadata,data);r=int(metadata['runtime'],16)
    def get(p,fmt):return struct.unpack(fmt,memory.read(p,struct.calcsize(fmt),'collision prune'))
    count=get(r+0xd68,'<I')[0];pool=get(r+0x708,'<Q')[0];vector=get(r+0xd70,'<Q')[0]
    if get(r+0x700,'<I')[0]!=504 or count>504:raise ValueError('Pool/count gate')
    pointers=get(vector,'<'+str(count)+'Q') if count else ()
    if len(set(pointers))!=count or any(p<pool or p>=pool+504*0x108 or (p-pool)%0x108 for p in pointers):
        raise ValueError('Invalid active pool pointers')
    indices={i:get(pool+i*0x108+0x60,'<h')[0] for i in range(504)}
    active=tuple((p-pool)//0x108 for p in pointers)
    if any(indices[p]!=i for i,p in enumerate(active)):raise ValueError('Active indices disagree')
    return dict(active=active,indices=indices,depths={i:get(pool+i*0x108+0xc0,'<d')[0] for i in range(504)})


def run(pid,tgm,out,timeout):
    if out.exists():raise ValueError('New output directory required')
    if not 1<=timeout<=60:raise ValueError('Timeout1..60 seconds required')
    before=capture(pid,tgm,runtime_contacts=True)
    if before['source_sha256']!=EXPECTED_SOURCE:raise ValueError('Source identity mismatch')
    r=before['runtime_contacts']['runtime'];base=int(before['loaded_image_base'],16)
    cfg=dict(runtime=r,entry=hex(base+0x98f150),after=hex(base+0x98f47f))
    source=Path(__file__).with_suffix('.js').read_text().replace('CONFIG',json.dumps(cfg),1)
    out.mkdir(parents=True);(out/'before.json').write_text(json.dumps(before,allow_nan=False))
    request=dict(pid=pid,script=source,out=str(out.resolve()),timeout=timeout,expected_phases=['collision_enter','collision_pruned'])
    subprocess.run(['node',str(Path(__file__).with_name('capture_runtime_force_phase_bridge.mjs'))],input=json.dumps(request),text=True,check=True)
    records=[];hashes={}
    for phase in request['expected_phases']:
        raw=(out/(phase+'.bin')).read_bytes();meta=json.loads((out/(phase+'-ranges.json')).read_bytes())
        if meta['runtime']!=r or meta['phase']!=phase:raise ValueError('Phase identity mismatch')
        records.append(decode(meta,raw));hashes[phase]=hashlib.sha256(raw).hexdigest()
    enter,leave=records;result=prune_collision_contacts(enter['active'],enter['depths'])
    indices={p:leave['indices'][p] for p in enter['active']}
    depth_equal=all(leave['depths'][p]==result['depth_writes'].get(p,enter['depths'][p]) for p in enter['active'])
    report=dict(source_sha256=before['source_sha256'],tgm_sha256=before['tgm_sha256'],configuration=cfg,raw_sha256=hashes,
                input_contacts=len(enter['active']),output_contacts=len(leave['active']),
                active_list_equal=result['active_pool_indices']==leave['active'],indices_equal=result['active_indices']==indices,
                depths_equal=depth_equal,replay=result,
                limitations=['Initial pruning only; candidate intersection/admission follows98f47f',
                             'Thread-boundary capture; Interceptor modifies code/timing and detaches after observation'])
    (out/'comparison.json').write_text(json.dumps(report,indent=2,allow_nan=False))
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('pid',type=int);p.add_argument('tgm',type=Path)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--timeout',type=int,default=45);a=p.parse_args()
    result=run(a.pid,a.tgm,a.out,a.timeout)
    print(json.dumps({k:v for k,v in result.items() if k not in ('replay','configuration')},indent=2))
