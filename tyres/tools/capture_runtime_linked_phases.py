"""Explicit source/profile-gated linked-phase recorder; import never attaches."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from capture_rf2_qsa_snapshot import capture,EXPECTED_SOURCE
from runtime_phase_order import PhaseOrder

RANGES=((0x400,0x300),(0xe18,0xd0),(0xee8,4),(0xef0,0x78),(0x12b0,0x48),(0x13d2,1))


def force_phase_extension():
    source=Path(__file__).with_name('capture_runtime_force_phase.js').read_text()
    start=source.index('function snapshot(phase) {');end=source.index('\nlistener=Interceptor.attach',start)
    function=source[start:end].replace('function snapshot(phase)','function linkedForceSnapshot(phase)',1)
    function=function.replace("kind:'snapshot'","kind:'force_snapshot'",1)
    function=function.replace('invocation:1,','invocation:1,thread:owner,boundary_sequence:serial-1,',1)
    return function+"""
const forceBarrier=barrier;
barrier=function(phase,edge,thread,args=null,context=null){
 forceBarrier(phase,edge,thread,args,context);
 if(phase==='contacts')linkedForceSnapshot('989870_'+edge);
};
"""


def atomic_json(path,value):
    path=Path(path)
    if path.exists():raise ValueError('Output already exists')
    temp=path.with_name(path.name+'.tmp')
    with temp.open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,allow_nan=False);f.write('\n')
    temp.rename(path)


def validate_payload(metadata,raw,runtime,sequence):
    if metadata['kind']!='barrier' or metadata['runtime']!=runtime or metadata['sequence']!=sequence:
        raise ValueError('Barrier identity mismatch')
    if type(metadata['thread']) is not int or metadata['thread']<=0:raise ValueError('Invalid thread')
    if len(raw)!=sum(n for _,n in RANGES) or metadata['total_bytes']!=len(raw):raise ValueError('Raw size mismatch')
    if len(metadata['ranges'])!=len(RANGES):raise ValueError('Named range count mismatch')
    offset=0;base=int(runtime,16)
    for row,(address,size) in zip(metadata['ranges'],RANGES):
        if int(row['address'],16)!=base+address or row['size']!=size or row['offset']!=offset:
            raise ValueError('Named range mismatch')
        offset+=size
    return hashlib.sha256(raw).hexdigest()


def validate_directory(out,runtime):
    out=Path(out);completion=json.loads((out/'bridge-complete.json').read_text())
    count=completion['barriers']
    if type(count) is not int or not 10<=count<=64 or completion['runtime']!=runtime:raise ValueError('Invalid barrier completion')
    if len(list(out.glob('[0-9][0-9][0-9].bin')))!=count:raise ValueError('Raw epoch count mismatch')
    order=PhaseOrder();records=[]
    for i in range(count):
        stem=f'{i:03d}';m=json.loads((out/(stem+'-ranges.json')).read_text());raw=(out/(stem+'.bin')).read_bytes()
        digest=validate_payload(m,raw,runtime,i);order.accept(m)
        records.append(dict(sequence=i,phase=m['phase'],edge=m['edge'],sha256=digest,bytes=len(raw)))
    if not order.done or order.thread!=completion['thread']:raise ValueError('Unfinished/mismatched invocation')
    return records,completion['thread']


def run(pid,tgm,out,*,timeout=45,replay_inputs=False,contact_topology=False,force_phase=False):
    if not 1<=timeout<=60:raise ValueError('Timeout 1..60 seconds required')
    out=Path(out);tgm=Path(tgm)
    if out.exists():raise ValueError('New output directory required')
    before=capture(pid,tgm,runtime_contacts=True,runtime_patch_tables=force_phase,
                   runtime_friction_cache=force_phase,runtime_thermal=force_phase)
    if before['source_sha256']!=EXPECTED_SOURCE:raise ValueError('Executable identity gate failed')
    if hashlib.sha256(tgm.read_bytes()).hexdigest()!=before['tgm_sha256']:raise ValueError('TGM changed during gate')
    c=before['realtime_controller']
    if c['test_mode']>-2 or c['pending_single_step']!=0 or c['sample_rate']<=0 or c['single_step_dt']!=1./c['sample_rate']:
        raise ValueError('Idle normal single-step controller required')
    runtime=before['runtime_contacts']['runtime'];base=before['loaded_image_base']
    config=dict(runtime=runtime,base=base)
    source=Path(__file__).with_suffix('.js').read_text().replace('const cfg=CONFIG','const cfg='+json.dumps(config),1)
    if replay_inputs:
        source=source.replace('function barrier(phase,edge,thread){','function persistentBarrier(phase,edge,thread){',1)
        source+='\n'+Path(__file__).with_name('capture_runtime_replay_inputs.js').read_text()
    if contact_topology:source+='\n'+Path(__file__).with_name('capture_linked_contact_topology.js').read_text()
    if force_phase:source+='\n'+force_phase_extension()
    binding=Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js')
    if not binding.is_file():raise FileNotFoundError('Existing Node Frida required')
    out.mkdir(parents=True);atomic_json(out/'before.json',before)
    if force_phase:(out/'force-phase').mkdir()
    request=dict(pid=pid,script=source,out=str(out.resolve()),timeout=timeout,runtime=runtime,replay_inputs=replay_inputs,contact_topology=contact_topology,force_phase=force_phase)
    subprocess.run(['node',str(Path(__file__).with_name('capture_runtime_linked_phases_bridge.mjs'))],
                   input=json.dumps(request),text=True,check=True)
    records,thread=validate_directory(out,runtime)
    replay=None
    if replay_inputs:
        from rf2_linked_replay_schema import validate_replay_inputs
        replay=validate_replay_inputs(out,runtime,thread,c['single_step_dt'])
    topology=[]
    if contact_topology:
        from rf2_linked_contact_topology import decode_topology
        for record in records:
            if (record['phase'],record['edge']) not in (('collision','leave'),('sector','leave'),('contacts','enter'),('contacts','leave')):continue
            stem=f"topology-{record['sequence']:03d}"
            metadata=json.loads((out/(stem+'-ranges.json')).read_text())
            if metadata['boundary_sequence']!=record['sequence'] or metadata['phase']!=record['phase'] or metadata['edge']!=record['edge']:
                raise ValueError('Topology boundary mismatch')
            decoded=decode_topology(metadata,(out/(stem+'.bin')).read_bytes(),runtime,thread)
            if (record['phase'],record['edge'])==('contacts','enter') and decoded['geometry_inputs'] is None:
                raise ValueError('Current contact geometry inputs required')
            topology.append(decoded)
    if hashlib.sha256(tgm.read_bytes()).hexdigest()!=before['tgm_sha256']:raise ValueError('TGM changed during capture')
    force_records=None
    if force_phase:
        from capture_runtime_force_phase import decode_epoch
        folder=out/'force-phase';force_records=[];enter=None
        for phase in ('989870_enter','989870_leave'):
            metadata=json.loads((folder/(phase+'-ranges.json')).read_text());raw=(folder/(phase+'.bin')).read_bytes()
            if metadata['runtime']!=runtime or metadata['phase']!=phase or hashlib.sha256(raw).hexdigest()!=metadata['sha256']:
                raise ValueError('Force-phase identity/hash mismatch')
            epoch=decode_epoch(metadata,raw,extra_pool_indices=() if enter is None else enter['active_pool_indices'])
            if enter is None:enter=epoch
            force_records.append(dict(phase=phase,sha256=metadata['sha256'],bytes=len(raw)))
        atomic_json(folder/'before.json',before)
        atomic_json(folder/'manifest.json',dict(source_sha256=EXPECTED_SOURCE,tgm_sha256=before['tgm_sha256'],runtime=runtime,
            parent_directory=str(out.resolve()),thread=thread,records=force_records,method='Same linked invocation contacts boundaries'))
    atomic_json(out/'manifest.json',dict(pid=pid,source_sha256=EXPECTED_SOURCE,tgm_sha256=before['tgm_sha256'],
        configuration=config,thread=thread,records=records,replay_inputs=replay,contact_topology=topology,force_phase=force_records,script_sha256=hashlib.sha256(source.encode()).hexdigest(),
        limitations=['Same invocation barriers and named persistent fields, not full contact replay inputs',
                     'Actual dt observed at native spill when replay_inputs enabled; otherwise controller metadata only',
                     'Interceptor changes code/timing; state reads only; no target function calls']))
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('pid',type=int);p.add_argument('tgm',type=Path)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--timeout',type=int,default=45)
    p.add_argument('--replay-inputs',action='store_true')
    p.add_argument('--contact-topology',action='store_true')
    p.add_argument('--force-phase',action='store_true')
    a=p.parse_args();print(run(a.pid,a.tgm,a.out,timeout=a.timeout,replay_inputs=a.replay_inputs,contact_topology=a.contact_topology,force_phase=a.force_phase))
