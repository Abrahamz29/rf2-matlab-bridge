"""Bounded aab010 input/output oracle; explicit execution only, no attach on import."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
from capture_rf2_qsa_snapshot import capture,EXPECTED_SOURCE
from capture_runtime_force_phase import EpochMemory

SIGNATURES=((0x98f150,'40555356574154415541564157488dac'),
 (0x99117c,'e88f9e11004533c9488b4308482b0348'),(0x991181,'4533c9488b4308482b0348c1f80685c0'))


def save_json(path,value):
    if path.exists():raise ValueError('Fresh output required')
    temp=path.with_name(path.name+'.tmp')
    with temp.open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')
    temp.rename(path)


def decode_epoch(meta,raw):
    if len(raw)>33000 or hashlib.sha256(raw).hexdigest()!=meta['sha256']:raise ValueError('Raw hash/budget')
    mem=EpochMemory(meta,raw);r=int(meta['runtime'],16)
    def u(a,f):return struct.unpack(f,mem.read(a,struct.calcsize(f),'late triangle field'))
    phase=meta['phase']
    if phase=='empty_list':
        a,b=u(r+0xda0,'<2Q')
        if a!=b:raise ValueError('Nonempty list mislabeled')
        return dict(phase=phase,triangle_count=0)
    if phase=='triangle_input':
        a,b=u(r+0xda0,'<2Q');i=meta['ordinal'];p=int(meta['primitive'],16)
        if a<0x10000 or a%8 or b<a or (b-a)%8 or (b-a)//8>512 or type(i) is not int or not 0<=i<(b-a)//8:
            raise ValueError('Triangle vector/ordinal bound')
        if u(a+i*8,'<Q')[0]!=p:raise ValueError('Primitive membership')
        indices=u(p,'<3I');positions=[]
        # The allocation pointer is one explicit input range, not a heap search.
        allocation_rows=[x for x in meta['ranges'] if x['label']=='vertex allocation pointer']
        if len(allocation_rows)!=1:raise ValueError('Vertex pointer provenance')
        allocation=u(int(allocation_rows[0]['address'],16),'<Q')[0]
        for index,address in zip(indices,meta['positions']):
            address=int(address,16)
            if address!=allocation+index*64+24 or not 0x10000<=address<0x800000000000-24:raise ValueError('Vertex address derivation')
            v=u(address,'<3d')
            if not all(map(math.isfinite,v)):raise ValueError('Nonfinite vertex')
            positions.append(v)
        if len(meta['positions'])!=3:raise ValueError('Three vertices required')
        return dict(phase=phase,ordinal=i,triangle_count=(b-a)//8,vertex_indices=indices,vertices=positions)
    if phase!='triangle_output':raise ValueError('Unknown phase')
    a,b=u(r+0xdb8,'<2Q');n=meta['record_count']
    if type(n) is not int or not 0<=n<=504 or b<a or b-a!=n*64 or a%8 or u(r+0x700,'<I')[0]!=504:
        raise ValueError('Output vector/pool bounds')
    candidates=[]
    for i in range(n):
        raw_record=mem.read(a+i*64,64,'candidate');index=struct.unpack_from('<I',raw_record)[0];values=struct.unpack_from('<7d',raw_record,8)
        if index>=504 or not all(map(math.isfinite,values)):raise ValueError('Invalid candidate')
        candidates.append(dict(pool_index=index,depth=values[0],point=values[1:4],normal=values[4:7]))
    return dict(phase=phase,record_count=n,candidates=candidates)


def validate_directory(directory,runtime,*,accepted_leaves=False,admission=False):
    directory=Path(directory);completion=json.loads((directory/'completion.json').read_text());kind=completion['result']
    if kind not in ('empty_triangle_list','all_observed_triangles_empty','nonempty_triangle'):raise ValueError('Completion kind')
    names=('empty_list',) if kind=='empty_triangle_list' else ('triangle_input','triangle_output')
    output=[];identity=None;hashes={}
    for phase in names:
        meta=json.loads((directory/(phase+'-ranges.json')).read_text());raw=(directory/(phase+'.bin')).read_bytes()
        if meta['runtime']!=runtime or meta['phase']!=phase:raise ValueError('Runtime/phase mismatch')
        key=tuple(meta.get(k) for k in ('thread','frame','ordinal','primitive'))
        if identity is not None and key!=identity:raise ValueError('Invocation/triangle identity')
        identity=key;output.append(decode_epoch(meta,raw));hashes[phase]=meta['sha256']
    empty=completion['empty_triangles']
    if type(empty) is not int or not 0<=empty<=512:raise ValueError('Empty count bound')
    if kind=='nonempty_triangle' and (not output[-1]['record_count'] or output[0]['ordinal']!=empty):raise ValueError('Nonempty result inconsistency')
    if kind=='all_observed_triangles_empty' and (output[-1]['record_count']!=0 or output[0]['ordinal']!=0 or output[0]['triangle_count']!=empty):raise ValueError('All-empty inconsistency')
    if kind=='empty_triangle_list' and empty!=0:raise ValueError('Empty list count inconsistency')
    result=dict(result=kind,empty_triangles=empty,epochs=output,raw_sha256=hashes)
    if accepted_leaves and kind!='empty_triangle_list':
        from rf2_accepted_leaf_schema import decode_leaves
        meta=json.loads((directory/'accepted_leaves-ranges.json').read_text())
        if meta['runtime']!=runtime or tuple(meta.get(k) for k in ('thread','frame','ordinal','primitive'))!=identity:
            raise ValueError('Accepted leaf identity')
        result['accepted_leaves']=decode_leaves(meta,(directory/'accepted_leaves.bin').read_bytes(),output[-1]['candidates'])
        hashes['accepted_leaves']=meta['sha256']
    if admission and kind!='empty_triangle_list':
        from rf2_triangle_admission_schema import decode_admission,validate_pair
        observed=[]
        for phase in ('admission_pre','admission_post'):
            meta=json.loads((directory/(phase+'-ranges.json')).read_text())
            if meta['runtime']!=runtime or tuple(meta.get(k) for k in ('thread','frame','ordinal','primitive'))!=identity:
                raise ValueError('Admission invocation identity')
            observed.append(decode_admission(meta,(directory/(phase+'.bin')).read_bytes(),output[-1]['candidates']))
            hashes[phase]=meta['sha256']
        result['admission']=validate_pair(*observed)
    return result


def run(pid,tgm,out,*,timeout=45,accepted_leaves=False,admission=False):
    if not 1<=timeout<=60:raise ValueError('Timeout1..60 required')
    if accepted_leaves and admission:raise ValueError('Choose one opt-in extension')
    out=Path(out);tgm=Path(tgm)
    if out.exists():raise ValueError('Fresh output directory required')
    before=capture(pid,tgm,runtime_contacts=True);c=before['realtime_controller']
    if before['source_sha256']!=EXPECTED_SOURCE or hashlib.sha256(tgm.read_bytes()).hexdigest()!=before['tgm_sha256']:raise ValueError('Source/TGM gate')
    if any(before['ui_flags'].values()) or c['test_mode']>-2 or c['pending_single_step'] or c['sample_rate']<=0 or c['single_step_dt']!=1./c['sample_rate']:raise ValueError('Idle gate')
    config=dict(runtime=before['runtime_contacts']['runtime'],base=before['loaded_image_base'],signatures=[dict(rva=r,hex=h) for r,h in SIGNATURES])
    config['accepted_leaves']=accepted_leaves
    if accepted_leaves:config['signatures'].append(dict(rva=0xaab7d5,hex='418b4d1c498b4320f20f1065a8'))
    config['admission']=admission
    if admission:config['signatures'].append(dict(rva=0x99127d,hex='41ffc6488b87a80d0000482b87a00d0000'))
    source=Path(__file__).with_suffix('.js').read_text().replace('const cfg=CONFIG','const cfg='+json.dumps(config),1)
    if accepted_leaves:
        source=source.replace("send({kind:'armed',runtime:runtime.toString()});",'')
        source+='\n'+Path(__file__).with_name('capture_accepted_leaves.js').read_text()+"\nsend({kind:'armed',runtime:runtime.toString()});"
    if admission:
        source=source.replace("send({kind:'armed',runtime:runtime.toString()});",'')
        source+='\n'+Path(__file__).with_name('capture_triangle_admission.js').read_text()+"\nsend({kind:'armed',runtime:runtime.toString()});"
    if not Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js').is_file():raise FileNotFoundError('Existing Frida binding required')
    out.mkdir(parents=True);save_json(out/'before.json',before)
    subprocess.run(['node',str(Path(__file__).with_name('capture_late_triangle_bridge.mjs'))],input=json.dumps(dict(pid=pid,script=source,out=str(out.resolve()),runtime=config['runtime'],timeout=timeout,accepted_leaves=accepted_leaves,admission=admission)),text=True,check=True)
    result=validate_directory(out,config['runtime'],accepted_leaves=accepted_leaves,admission=admission)
    if hashlib.sha256(tgm.read_bytes()).hexdigest()!=before['tgm_sha256']:raise ValueError('TGM changed')
    save_json(out/'observation.json',result)
    save_json(out/'manifest.json',dict(source_sha256=EXPECTED_SOURCE,tgm_sha256=before['tgm_sha256'],configuration=config,
        pid=pid,script_sha256=hashlib.sha256(source.encode()).hexdigest(),observation=result,
        limitations=['Partial aab010 input oracle: collision geometry structure remains implicit','Empty results are observations, not model validation',
                     'Interceptor modifies code/timing; bounded state reads only']))
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('pid',type=int);p.add_argument('tgm',type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--timeout',type=int,default=45)
    p.add_argument('--accepted-leaves',action='store_true')
    p.add_argument('--admission',action='store_true')
    a=p.parse_args();print(run(a.pid,a.tgm,a.out,timeout=a.timeout,accepted_leaves=a.accepted_leaves,admission=a.admission))
