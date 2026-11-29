"""Explicit opt-in one-row capture; source/profile/idle gate before attachment."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_collision_buckets import segment_row_buckets
from capture_rf2_qsa_snapshot import capture,EXPECTED_SOURCE
from capture_runtime_force_phase import EpochMemory

SIGNATURES=(
 (0x98f150,'40555356574154415541564157488dac'),
 (0x9907c9,'f20f10b8c8feffff488b4c246048894d'),
 (0x9908c4,'4c8bd8488d85201b00004c2bd849c1fb'),
 (0x990a66,'8d5ef4895dc0498bc4488945d0b90600'))


def classify_failure(diagnostics):
    """Classify observed counters without inferring an unobserved native path."""
    rows=diagnostics['rows']
    if len(rows)>6 or any(type(x['sample_count']) is not int or not 0<=x['sample_count']<=504 for x in rows):
        raise ValueError('Invalid diagnostic row counts')
    if diagnostics['entry_matches']!=1:return 'entry_identity_not_established'
    if any(diagnostics[k+'_hits']!=diagnostics[k+'_matches'] for k in ('origin','input','output')):
        return 'mid_hook_identity_mismatch_observed'
    if diagnostics['origin_matches']==0:return 'no_origin_hook_observed'
    if len(rows)==6 and all(x['sample_count']==0 for x in rows) and diagnostics['output_matches']==6:
        return 'six_native_empty_broadphase_rows_observed'
    return 'incomplete_row_observation'


def save_json(path,value):
    if path.exists():raise ValueError('Fresh output required')
    temporary=path.with_name(path.name+'.tmp')
    with temporary.open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')
    temporary.rename(path)


def compare_epochs(input_meta,input_raw,output_meta,output_raw):
    for m,b,phase in ((input_meta,input_raw,'bucket_input'),(output_meta,output_raw,'bucket_output')):
        if m['phase']!=phase or len(b)>40000 or hashlib.sha256(b).hexdigest()!=m['sha256']:raise ValueError('Epoch identity/hash/budget')
    for key in ('runtime','thread','frame','row','sample_count'):
        if input_meta[key]!=output_meta[key]:raise ValueError('Row identity mismatch')
    n=input_meta['sample_count']
    if type(n) is not int or not 1<=n<=504:raise ValueError('Offline504 sample ceiling')
    runtime=int(input_meta['runtime'],16);frame=int(input_meta['frame'],16);start=frame+0x1b20
    row=input_meta['row']
    if type(row) is not int or row not in range(0,36,7) or int(input_meta['origin_address'],16)!=frame+0x420+row*24:
        raise ValueError('Terrain row source address')
    mi=EpochMemory(input_meta,input_raw);mo=EpochMemory(output_meta,output_raw)
    def unpack(mem,a,fmt):return struct.unpack(fmt,mem.read(a,struct.calcsize(fmt),'bucket field'))
    origin=unpack(mi,int(input_meta['origin_address'],16),'<d')[0];scale=unpack(mi,runtime+0x728,'<d')[0]
    pointer,mapping=unpack(mi,runtime+0xdf8,'<2Q')
    if pointer!=int(input_meta['segment_pointer'],16) or mapping!=int(input_meta['mapping_pointer'],16):raise ValueError('Pointer identity')
    if not 0x10000<=pointer<0x800000000000 or pointer%8 or not 0x10000<=mapping<0x800000000000-1008 or mapping%2:
        raise ValueError('Pointer bounds/alignment')
    permitted=set(unpack(mi,mapping,'<504H'));ids=unpack(mi,start,'<'+str(n)+'I')
    if any(i not in permitted for i in ids):raise ValueError('Segment mapping membership')
    if any(pointer+i*48+48>0x800000000000 for i in ids):raise ValueError('Referenced segment pointer range')
    # Sparse uint16 mapping is allowed; allocate only the referenced records.
    segments={i:unpack(mi,pointer+i*48,'<6d') for i in set(ids)}
    compact_ids={index:j for j,index in enumerate(segments)};compact=tuple(segments.values())
    reverse=tuple(segments);predicted=segment_row_buckets(compact,tuple(compact_ids[i] for i in ids),row_origin_z=origin,inverse_spacing=scale)
    predicted=tuple(tuple(reverse[j] for j in bucket) for bucket in predicted)
    begins=unpack(mo,frame,'<6Q');ends=unpack(mo,frame+0x50,'<6Q');native=[]
    for j,(a,b) in enumerate(zip(begins,ends)):
        if a!=start+(j+1)*n*4 or b<a or b>a+n*4 or (b-a)%4:raise ValueError('Bucket slab bounds')
        native.append(unpack(mo,a,'<'+str((b-a)//4)+'I') if b>a else ())
    return dict(sample_count=n,row=input_meta['row'],origin_z=origin,inverse_spacing=scale,
                sample_indices=ids,predicted=predicted,native=tuple(native),exact_buckets=sum(a==b for a,b in zip(predicted,native)),
                input_sha256=input_meta['sha256'],output_sha256=output_meta['sha256'])


def run(pid,tgm,out,*,timeout=45):
    if not 1<=timeout<=60:raise ValueError('Timeout1..60 required')
    out=Path(out);tgm=Path(tgm)
    if out.exists():raise ValueError('Fresh capture directory required')
    before=capture(pid,tgm,runtime_contacts=True)
    if before['source_sha256']!=EXPECTED_SOURCE or hashlib.sha256(tgm.read_bytes()).hexdigest()!=before['tgm_sha256']:raise ValueError('Source/TGM gate')
    c=before['realtime_controller']
    if any(before['ui_flags'].values()) or c['test_mode']>-2 or c['pending_single_step']!=0 or c['sample_rate']<=0 or c['single_step_dt']!=1./c['sample_rate']:raise ValueError('Idle single-step gate')
    config=dict(runtime=before['runtime_contacts']['runtime'],base=before['loaded_image_base'],signatures=[dict(rva=r,hex=h) for r,h in SIGNATURES])
    source=Path(__file__).with_suffix('.js').read_text().replace('const cfg=CONFIG','const cfg='+json.dumps(config),1)
    if not Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').is_file():raise FileNotFoundError('Existing Frida binding required')
    out.mkdir(parents=True);save_json(out/'before.json',before)
    subprocess.run(['node',str(Path(__file__).with_name('capture_collision_buckets_bridge.mjs'))],
        input=json.dumps(dict(pid=pid,script=source,out=str(out.resolve()),runtime=config['runtime'],timeout=timeout)),text=True,check=True)
    pairs=[]
    for phase in ('bucket_input','bucket_output'):
        m=json.loads((out/(phase+'-ranges.json')).read_text());b=(out/(phase+'.bin')).read_bytes()
        if m['runtime']!=config['runtime']:raise ValueError('Captured runtime mismatch')
        pairs.extend((m,b))
    report=compare_epochs(*pairs)
    if hashlib.sha256(tgm.read_bytes()).hexdigest()!=before['tgm_sha256']:raise ValueError('TGM changed')
    save_json(out/'comparison.json',report)
    save_json(out/'manifest.json',dict(source_sha256=EXPECTED_SOURCE,tgm_sha256=before['tgm_sha256'],pid=pid,configuration=config,
        script_sha256=hashlib.sha256(source.encode()).hexdigest(),raw_sha256=[report['input_sha256'],report['output_sha256']],
        limitations=['One nonempty terrain row; bounded conservative504 index ceiling','Interceptor modifies code/timing; no native data writes',
                     'Bucket parity does not validate broadphase/terrain sampling']))
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('pid',type=int);p.add_argument('tgm',type=Path);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--timeout',type=int,default=45);a=p.parse_args();print(run(a.pid,a.tgm,a.out,timeout=a.timeout))
