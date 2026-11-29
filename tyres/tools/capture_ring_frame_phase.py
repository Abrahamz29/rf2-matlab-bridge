"""Explicit source/profile-gated caller-tail capture; no attach on import.

Interceptor modifies code/timing; captured state itself is only read. No target
function invocation, heap scans or unrelated process data are requested.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
from capture_rf2_qsa_snapshot import capture,EXPECTED_SOURCE
from capture_runtime_force_phase import EpochMemory
from capture_rigid_ring_phase import decode_epoch as decode_rigid

PHASES=('frame_enter','frame_leave')


def decode_epoch(metadata,data):
    if metadata['phase'] not in PHASES or len(data)>1024:raise ValueError('Invalid frame epoch')
    r=int(metadata['runtime'],16)
    if int(metadata['body'],16)!=r+0xe10:raise ValueError('Body/runtime mismatch')
    memory=EpochMemory(metadata,data)
    # Reuse named rigid fields; only phase metadata is adapted, no state supplied.
    rigid=decode_rigid(dict(metadata,phase='impulse_enter'),data)
    def doubles(address,n):return struct.unpack('<'+str(n)+'d',memory.read(address,n*8,'frame input'))
    mass=doubles(r+0xe18,1)[0]
    moments=tuple(doubles(r+0x420+i*0x60,3) for i in range(8))
    acceleration=doubles(int(metadata['acceleration'],16),3)
    enabled=memory.read(r+0x13d2,1,'tail flag')[0]
    if enabled==0:raise ValueError('Enabled caller branch required')
    if not all(map(math.isfinite,(mass,*acceleration,*(x for v in moments for x in v)))):
        raise ValueError('Nonfinite frame input')
    return dict(rigid,phase=metadata['phase'],runtime=metadata['runtime'],mass=mass,
                enabled=enabled,sector_first_moments=moments,external_acceleration=acceleration)


def run(pid,tgm,out,*,timeout=45):
    if not 1<=timeout<=60:raise ValueError('Timeout 1..60 seconds required')
    out=Path(out)
    if out.exists():raise ValueError('New output directory required')
    before=capture(pid,tgm,runtime_contacts=True)
    if before['source_sha256']!=EXPECTED_SOURCE:raise ValueError('Executable hash gate failed')
    controller=before['realtime_controller']
    if controller['test_mode']>-2 or controller['pending_single_step']!=0 or controller['sample_rate']<=0:
        raise ValueError('Idle normal mode SingleTimestep required')
    dt=controller['single_step_dt']
    if not math.isfinite(dt) or dt<=0 or dt!=1./controller['sample_rate']:raise ValueError('Controller dt mismatch')
    runtime=int(before['runtime_contacts']['runtime'],16);base=int(before['loaded_image_base'],16)
    config=dict(runtime=hex(runtime),body=hex(runtime+0xe10),enter=hex(base+0x9acd39),
                leave=hex(base+0x9ad088),drift_dt=hex(base+0xab37fe),expected_dt=dt)
    source=Path(__file__).with_suffix('.js').read_text().replace('CONFIG',json.dumps(config),1)
    binding=Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js')
    if not binding.is_file():raise FileNotFoundError('Existing Node Frida binding required')
    out.mkdir(parents=True);(out/'before.json').write_text(json.dumps(before,indent=2,allow_nan=False))
    request=dict(pid=pid,script=source,out=str(out.resolve()),timeout=timeout)
    subprocess.run(['node',str(Path(__file__).with_name('capture_ring_frame_phase_bridge.mjs'))],
                   input=json.dumps(request),text=True,check=True)
    hashes={};identities=[]
    for phase in PHASES:
        metadata=json.loads((out/(phase+'-ranges.json')).read_text());data=(out/(phase+'.bin')).read_bytes()
        if metadata['body']!=config['body'] or metadata['runtime']!=config['runtime']:raise ValueError('Captured target mismatch')
        result=decode_epoch(metadata,data);hashes[phase]=hashlib.sha256(data).hexdigest()
        identities.append((metadata['frame'],metadata['acceleration']))
        (out/(phase+'.json')).write_text(json.dumps(result,indent=2,allow_nan=False))
    if identities[0]!=identities[1]:raise ValueError('Caller identity changed')
    observed=json.loads((out/'dt.json').read_text())
    if observed['value']!=dt:raise ValueError('Observed dt mismatch')
    manifest=dict(pid=pid,source_sha256=before['source_sha256'],tgm_sha256=before['tgm_sha256'],
                  configuration=config,dt_observation=observed,raw_sha256=hashes,
                  limitations=['Only enabled caller tail, same runtime/thread/frame',
                               'Native drift dt observed; unchanged caller XMM11 supplies both integrator calls',
                               'Acceleration pointer is argument7 at RBP+7f, exactly 24 bytes read',
                               'Interceptor changes code/timing; no target state writes or target calls'])
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('pid',type=int);p.add_argument('tgm',type=Path)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--timeout',type=int,default=45)
    a=p.parse_args();print(run(a.pid,a.tgm,a.out,timeout=a.timeout))
