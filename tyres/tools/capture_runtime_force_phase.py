"""One scoped989870 Frida hook; root/operator explicitly runs capture.

Uses existing source/profile/idle gate before attach. No target function calls,
physics writes or scanning. Raw epoch buffers are decoded offline.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from capture_rf2_qsa_snapshot import capture,EXPECTED_SOURCE
from rf2_runtime_contact_snapshot import read_runtime_contacts


class EpochMemory:
    def __init__(self,metadata,data):
        self.metadata=metadata;self.data=data;self.ranges=[]
        if metadata['total_bytes']!=len(data) or len(data)>1000000:raise ValueError('Epoch byte budget mismatch')
        for row in metadata['ranges']:
            start=int(row['address'],16);offset=row['offset'];size=row['size']
            if start<0x10000 or size<=0 or offset<0 or offset+size>len(data):raise ValueError('Invalid raw range')
            self.ranges.append((start,size,offset))
    def read(self,address,size,label):
        if size<=0:raise ValueError('Positive bounded read required')
        for start,n,offset in self.ranges:
            if start<=address and address+size<=start+n:
                return self.data[offset+address-start:offset+address-start+size]
        raise ValueError(f'Uncaptured range {address:#x}+{size}: {label}')


def decode_epoch(metadata,data,extra_pool_indices=(),*,source_stored_cache=False,prepared_patch_tables=None):
    memory=EpochMemory(metadata,data);r=int(metadata['runtime'],16);read=memory.read
    rc=read_runtime_contacts(read,r,include_patch_tables=True,include_friction_cache=True,include_thermal=True,
                             source_stored_cache=source_stored_cache,
                             prepared_patch_tables=prepared_patch_tables)
    active=tuple(c['pool_index'] for c in rc['contacts'])
    pool=struct.unpack('<Q',read(r+0x708,8,'pool'))[0]
    # Fullpool output is needed because removal invalidates active-list membership.
    all_records=[]
    for index in sorted(set(active)|set(extra_pool_indices)):
        if type(index) is not int or not 0<=index<504:raise ValueError('Pool index outside captured allocation')
        b=read(pool+index*0x108,0x108,'full pool record');v=struct.unpack_from('<12d',b)
        signed,cache,cell,material,states=struct.unpack_from('<hHHBB',b,0x60)
        all_records.append(dict(pool_index=index,active_index=signed,cache_index_62=cache,geometry_cell=cell,material_index=material,packed_states=states,
            anchors=tuple(struct.unpack_from('<3d',b,0x68+j*0x18) for j in range(2)),
            history_velocity=tuple((struct.unpack_from('<d',b,0x98+j*8)[0],struct.unpack_from('<d',b,0xa8+j*8)[0]) for j in range(2)),
            micro_history_b8=struct.unpack_from('<2f',b,0xb8),thermal_state=dict(temperatures=v[:5],remaining_time_28=v[5],thickness_30=v[6],reciprocal_38=v[7],coefficients_40_58=v[8:]),
            wear_grip_f8=struct.unpack_from('<d',b,0xf8)[0]))
    return dict(phase=metadata['phase'],invocation=metadata['invocation'],runtime=metadata['runtime'],runtime_contacts=rc,
        active_pool_indices=active,all_pool_records=all_records,
        force=struct.unpack('<3d',read(r+0xe20,24,'force seed/result')),
        torque=struct.unpack('<3d',read(r+0xf38,24,'torque seed/result')))


def run(pid,tgm,out,*,timeout=45):
    if not 1<=timeout<=60:raise ValueError('Timeout must be1..60seconds')
    if out.exists():raise ValueError('Choose a new output directory')
    before=capture(pid,tgm,runtime_contacts=True,runtime_patch_tables=True,runtime_friction_cache=True,runtime_thermal=True)
    if before['source_sha256']!=EXPECTED_SOURCE:raise ValueError('Exact executable hash required')
    runtime=before['runtime_contacts']['runtime'];base=int(before['loaded_image_base'],16)
    config=dict(runtime=runtime,entry=hex(base+0x989870))
    script_source=Path(__file__).with_suffix('.js').read_text().replace('CONFIG',json.dumps(config),1)
    # Installed Node binding only; no package installation or Python frida needed.
    binding=Path('C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js')
    if not binding.is_file():raise FileNotFoundError('Installed Node Frida binding not found')
    out.mkdir(parents=True)
    (out/'before.json').write_text(json.dumps(before,indent=2,allow_nan=False))
    bridge=Path(__file__).with_name('capture_runtime_force_phase_bridge.mjs')
    request=dict(pid=pid,script=script_source,out=str(out.resolve()),timeout=timeout)
    subprocess.run(['node',str(bridge)],input=json.dumps(request),text=True,check=True)
    epochs=[]
    for phase in ('989870_enter','989870_leave'):
        meta=json.loads((out/(phase+'-ranges.json')).read_text())
        data=(out/(phase+'.bin')).read_bytes()
        epochs.append((meta,data))
    for meta,data in epochs:
        (out/(meta['phase']+'.bin')).write_bytes(data)
        meta['sha256']=hashlib.sha256(data).hexdigest()
        (out/(meta['phase']+'-ranges.json')).write_text(json.dumps(meta,indent=2))
    (out/'before.json').write_text(json.dumps(before,indent=2,allow_nan=False))
    decoded=[decode_epoch(*epochs[0])]
    decoded.append(decode_epoch(*epochs[1],extra_pool_indices=decoded[0]['active_pool_indices']))
    enter_pools=decoded[0]['active_pool_indices'];all_leave={c['pool_index']:c for c in decoded[1]['all_pool_records']}
    decoded[1]['runtime_contacts']['contacts']=[all_leave[p] for p in enter_pools]
    for (meta,data),epoch in zip(epochs,decoded):
        name=meta['phase'];(out/(name+'.bin')).write_bytes(data)
        meta['sha256']=hashlib.sha256(data).hexdigest()
        (out/(name+'-ranges.json')).write_text(json.dumps(meta,indent=2))
        (out/(name+'.json')).write_text(json.dumps(epoch,indent=2,allow_nan=False))
    (out/'manifest.json').write_text(json.dumps(dict(pid=pid,source_sha256=before['source_sha256'],tgm_sha256=before['tgm_sha256'],
        runtime=runtime,entry=config['entry'],timeout=timeout,method='One scopedInterceptor invocation; bounded raw copies then offline decode',
        limitation='Callback thread boundary, not a process-wide suspension; hook instrumentation changes timing'),indent=2))
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('pid',type=int);p.add_argument('tgm',type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--timeout',type=int,default=45)
    a=p.parse_args();print(run(a.pid,a.tgm,a.out,timeout=a.timeout))
