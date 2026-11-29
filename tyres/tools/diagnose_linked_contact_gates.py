"""Offline geometric no-op diagnostic; profile/material inputs are idle epoch."""
import argparse
import json
from pathlib import Path
import struct
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from analyze_native_linked_phases import analyze
from capture_runtime_force_phase import EpochMemory
from capture_runtime_linked_phases import atomic_json
from rf2_linked_contact_topology import decode_topology
from runtime_contact_geometry import prepare_contact_geometry,profile_from_runtime52


def diagnose(directory):
    directory=Path(directory);analyze(directory)
    m=json.loads((directory/'manifest.json').read_text());before=json.loads((directory/'before.json').read_text())['runtime_contacts']
    runtime=m['configuration']['runtime'];r=int(runtime,16)
    row=next(x for x in m['records'] if x['phase']=='contacts' and x['edge']=='enter');i=row['sequence']
    meta=json.loads((directory/f'{i:03d}-ranges.json').read_text());mem=EpochMemory(meta,(directory/f'{i:03d}.bin').read_bytes())
    def d(off,n):return struct.unpack('<'+str(n)+'d',mem.read(r+off,n*8,'phase geometry'))
    o=d(0xea0,9);center=d(0xe50,3);axes=[tuple(o[j+3*k] for k in range(3)) for j in range(3)]
    tm=json.loads((directory/f'topology-{i:03d}-ranges.json').read_text());raw=(directory/f'topology-{i:03d}.bin').read_bytes()
    top=decode_topology(tm,raw,runtime,m['thread'])
    saved=next(x for x in m['contact_topology'] if x['boundary_sequence']==i)
    if top['raw_sha256']!=saved['raw_sha256']:raise ValueError('Topology manifest hash mismatch')
    memory=EpochMemory(tm,raw);pool=struct.unpack('<Q',memory.read(r+0x708,8,'pool'))[0]
    thickness={c['material_index']:c['material_thickness_68'] for c in before['contacts']}
    geometry_inputs=top.get('geometry_inputs')
    profile=before['runtime52']
    if geometry_inputs is not None:
        thickness=dict(enumerate(geometry_inputs['material_thickness_68']));profile=geometry_inputs['runtime52']
    rows=[]
    for contact in top['contacts']:
        data=memory.read(pool+contact['pool_index']*0x108,0x108,'descriptor')
        cell=struct.unpack_from('<H',data,0x64)[0];material=data[0x66]
        normal=struct.unpack_from('<3d',data,0xc8);plane=struct.unpack_from('<d',data,0xe0)[0]
        g=prepare_contact_geometry(axis_a=axes[0],axis_b=axes[1],axis_c=axes[2],ring_center=center,
            normal=normal,plane_constant=plane,geometry_cell=cell,profile_float4=profile_from_runtime52(profile,material),
            material_thickness_68=thickness[material],remaining_thickness_30=contact['thickness'])
        whole=contact['packed_states']==0 and g.positive_depth_count==0
        rows.append(dict(pool_index=contact['pool_index'],material=material,cell=cell,candidate_depth=contact['candidate_depth'],
            packed_states=contact['packed_states'],depths=g.depths,positive_depth_count=g.positive_depth_count,
            conditional_first_gate='whole_contact_zero_state_no_positive_depth' if whole else
                ['new_bristle_nonpositive_depth' if x<=0 else 'continues_to_load' for x in g.depths[:2]]))
    return dict(directory=str(directory),contacts=rows,whole_gate_count=sum(x['positive_depth_count']==0 for x in rows),
                geometry_input_epoch='contacts_enter' if geometry_inputs is not None else 'idle_before',
                limitations=['Ring orientation/center and contact descriptors are exact contacts-enter epoch',
                 'Profile52/material68 are current contacts-enter epoch' if geometry_inputs is not None else 'Profile52/material68 use idle-before epoch',
                 'Geometry sine/cosine uses host library; no native bit-parity claim',
                 'No direct capture of native stack depth intermediates; this is reconstructed gate evaluation'])


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('--output',required=True,type=Path)
    a=p.parse_args();result=diagnose(a.directory);atomic_json(a.output,result)
    print(json.dumps(result,indent=2))
