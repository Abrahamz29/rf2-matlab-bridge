"""Prepare/run one source/profile-gated impulse/drift observation (explicit CLI).

No attachment occurs on import. Uses installed Node Frida, never target calls
or state writes; Interceptor itself changes executable instrumentation/timing.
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

PHASES=('impulse_enter','impulse_leave','drift_enter','drift_leave')


def decode_epoch(metadata,data):
    memory=EpochMemory(metadata,data);b=int(metadata['body'],16)
    if metadata['phase'] not in PHASES or len(data)>1024:raise ValueError('Unknown/big rigid phase')
    def values(offset,count):return struct.unpack('<'+str(count)+'d',memory.read(b+offset,count*8,'rigid state'))
    state=dict(position=values(0x40,3),velocity=values(0x28,3),orientation=values(0x90,9),
               momentum=values(0x110,3),angular_velocity=values(0xe0,3),inverse_mass=values(0x58,1)[0],
               principal_inertia=values(0x140,3),inverse_principal_inertia=values(0xf8,3),
               inverse_world_inertia=values(0x60,6),
               rotation_counter=struct.unpack('<I',memory.read(b+0xd8,4,'counter'))[0])
    force=values(0x10,3);torque=values(0x128,3)
    flat=[v for key,value in state.items() for v in (value if isinstance(value,tuple) else (value,))]+list(force)+list(torque)
    if not all(map(math.isfinite,flat)):raise ValueError('Nonfinite integration capture')
    return dict(phase=metadata['phase'],body=metadata['body'],state=state,force=force,torque=torque,
                raw_sha256=hashlib.sha256(data).hexdigest())


def run(pid,tgm,out,*,timeout=45):
    if not 1<=timeout<=60:raise ValueError('Timeout1..60 seconds required')
    out=Path(out)
    if out.exists():raise ValueError('New output directory required')
    before=capture(pid,tgm,runtime_contacts=True)
    if before['source_sha256']!=EXPECTED_SOURCE:raise ValueError('Executable hash gate failed')
    controller=before['realtime_controller']
    if controller['test_mode']>-2 or controller['pending_single_step']!=0 or controller['sample_rate']<=0:
        raise ValueError('Idle normal mode SingleTimestep required')
    dt=controller['single_step_dt']
    if dt!=1./controller['sample_rate']:raise ValueError('Controller dt mismatch')
    runtime=int(before['runtime_contacts']['runtime'],16);base=int(before['loaded_image_base'],16)
    config=dict(body=hex(runtime+0xe10),impulse=hex(base+0xab3d40),drift=hex(base+0xab3790),
                drift_dt=hex(base+0xab37fe),expected_dt=dt)
    source=Path(__file__).with_suffix('.js').read_text().replace('CONFIG',json.dumps(config),1)
    binding=Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js')
    if not binding.is_file():raise FileNotFoundError('Existing Node Frida binding required')
    out.mkdir(parents=True);(out/'before.json').write_text(json.dumps(before,indent=2,allow_nan=False))
    request=dict(pid=pid,script=source,out=str(out.resolve()),timeout=timeout)
    subprocess.run(['node',str(Path(__file__).with_name('capture_rigid_ring_phase_bridge.mjs'))],
                   input=json.dumps(request),text=True,check=True)
    for phase in PHASES:
        metadata=json.loads((out/(phase+'-ranges.json')).read_text());data=(out/(phase+'.bin')).read_bytes()
        if metadata['body']!=config['body']:raise ValueError('Captured body mismatch')
        result=decode_epoch(metadata,data)
        (out/(phase+'.json')).write_text(json.dumps(result,indent=2,allow_nan=False))
    observed=json.loads((out/'dt.json').read_text())
    if observed['value']!=dt:raise ValueError('Observed dt mismatch')
    manifest=dict(pid=pid,source_sha256=before['source_sha256'],tgm_sha256=before['tgm_sha256'],
                  configuration=config,dt_observation=observed,
                  limitations=['Runtime+e10 matches both RCX targets; same-thread ordered single invocation only',
                               'XMM1 drift dt observed from its native stack save atab37fe',
                               'Impulse dt equality is derived from9ac770 passing unchanged callee-savedXMM11 to both calls',
                               'Read-only state observation, but Interceptor instrumentation changes code/timing',
                               'Instruction callback and named byte ranges; no process-wide atomicity'])
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2))
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('pid',type=int);p.add_argument('tgm',type=Path)
    p.add_argument('--out',required=True,type=Path);p.add_argument('--timeout',type=int,default=45)
    a=p.parse_args();print(run(a.pid,a.tgm,a.out,timeout=a.timeout))
