"""Offline bounded decoding of optional linked gas/body/acceleration inputs."""
import hashlib
import json
import math
from pathlib import Path
import struct
from capture_runtime_force_phase import EpochMemory
from rf2_runtime_volume_snapshot import read_runtime_volume_lookup


def validate_replay_inputs(directory,runtime,thread,expected_dt):
    directory=Path(directory);r=int(runtime,16);records={};decoded={}
    for name in ('gas_enter','gas_leave','coupling_enter','coupling_leave','frame_enter'):
        raw=(directory/('replay-'+name+'.bin')).read_bytes()
        m=json.loads((directory/('replay-'+name+'-ranges.json')).read_text())
        if m['kind']!='replay_inputs' or m['runtime']!=runtime or m['thread']!=thread or m['phase']+'_'+m['edge']!=name:
            raise ValueError('Replay identity mismatch')
        if len(raw)>1000000 or len(m['ranges'])>20:raise ValueError('Replay budget')
        memory=EpochMemory(m,raw)
        def unpack(address,fmt):return struct.unpack(fmt,memory.read(address,struct.calcsize(fmt),'replay field'))
        def doubles(address,n):
            v=unpack(address,'<'+str(n)+'d')
            if not all(map(math.isfinite,v)):raise ValueError('Nonfinite replay input')
            return v
        if name.startswith('gas'):
            vector=unpack(r+0x1270,'<3Q');values=unpack(r+0x1298,'<3Q')
            def count(v,stride):
                a,b,c=v
                if not 0x10000<=a<=b<=c<0x800000000000 or a%8 or (b-a)%stride or (c-a)%stride:
                    raise ValueError('Cp vector layout')
                n=(b-a)//stride
                if not 1<=n<4097 or (c-a)//stride>4096:raise ValueError('Cp bounds')
                return n
            n=count(vector,16)
            if count(values,8)!=n:raise ValueError('Cp lengths differ')
            axis=doubles(vector[0],n*2);policy=unpack(r+0x1288,'<4f')
            if not all(map(math.isfinite,policy)) or any(axis[i]>=axis[i+2] for i in range(0,len(axis)-2,2)):raise ValueError('Cp axis/policy')
            decoded[name]=dict(cp_axis=tuple(zip(axis[::2],axis[1::2])),cp_values=doubles(values[0],n),
                cp_policy=policy,gas_factor=doubles(r+0x1268,1)[0],thermal_enabled=bool(unpack(r+0x13d0,'<B')[0]),
                volume=read_runtime_volume_lookup(memory.read,r))
        elif name.startswith('coupling'):
            b=int(m['body'],16);body=None
            if b:
                if not 0x10000<=b<0x800000000000 or b%8:raise ValueError('Body pointer')
                body=dict(position=doubles(b+0x40,3),velocity=doubles(b+0x28,3),orientation=doubles(b+0x90,9),
                          angular_velocity=doubles(b+0xe0,3),force=doubles(b+0x10,3),torque=doubles(b+0x128,3))
            coeffs=unpack(r+0x1050,'<12f')
            if not all(map(math.isfinite,coeffs)):raise ValueError('Nonfinite lookup coefficients')
            decoded[name]=dict(body_pointer=m['body'],body=body,coefficients12=coeffs,
                              stiffness6=doubles(r+0x1370,6),damping6=doubles(r+0x13a0,6),
                              damping_power=doubles(r+0x1408,1)[0])
        else:decoded[name]=dict(external_acceleration=doubles(int(m['acceleration'],16),3))
        records[name]=dict(sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw))
    if decoded['gas_enter']!=decoded['gas_leave']:raise ValueError('Prepared gas inputs changed during gas phase')
    if decoded['coupling_enter']['body_pointer']!=decoded['coupling_leave']['body_pointer']:raise ValueError('Body identity changed')
    for key in ('coefficients12','stiffness6','damping6'):
        if decoded['coupling_enter'][key]!=decoded['coupling_leave'][key]:raise ValueError('Coupling constants changed')
    dt=json.loads((directory/'native-dt.json').read_text())
    if dt['runtime']!=runtime or dt['thread']!=thread or not math.isfinite(dt['value']) or dt['value']<=0 or dt['value']!=expected_dt:
        raise ValueError('Actual dt mismatch')
    return dict(records=records,decoded=decoded,native_dt=dt)
