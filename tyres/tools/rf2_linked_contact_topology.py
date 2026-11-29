"""Bounded offline active contact descriptors at linked phase boundaries."""
import hashlib
import math
import struct
from capture_runtime_force_phase import EpochMemory


def decode_topology(metadata,raw,runtime,thread):
    if metadata['kind']!='contact_topology' or metadata['runtime']!=runtime or metadata['thread']!=thread:
        raise ValueError('Contact topology identity')
    if (metadata['phase'],metadata['edge']) not in (('collision','leave'),('sector','leave'),('contacts','enter'),('contacts','leave')):
        raise ValueError('Unapproved topology phase')
    if len(raw)>150000:raise ValueError('Topology byte ceiling')
    mem=EpochMemory(metadata,raw);r=int(runtime,16)
    def unpack(a,f):return struct.unpack(f,mem.read(a,struct.calcsize(f),'topology'))
    count=unpack(r+0x700,'<I')[0];pool=unpack(r+0x708,'<Q')[0]
    active=unpack(r+0xd68,'<I')[0];vector=unpack(r+0xd70,'<Q')[0]
    if count!=504 or active>count or pool<0x10000 or pool%8:raise ValueError('Pool gate')
    pointers=unpack(vector,'<'+str(active)+'Q') if active else ()
    if len(set(pointers))!=active:raise ValueError('Duplicate active pointer')
    contacts=[]
    for i,p in enumerate(pointers):
        d=p-pool
        if d<0 or d%0x108 or d//0x108>=count:raise ValueError('Pool membership')
        data=mem.read(p,0x108,'active contact')
        if struct.unpack_from('<h',data,0x60)[0]!=i:raise ValueError('Inverse active index')
        contacts.append(dict(pool_index=d//0x108,active_index=i,packed_states=data[0x67],
            descriptor_sha256=hashlib.sha256(data).hexdigest(),temperatures=struct.unpack_from('<5d',data),
            thickness=struct.unpack_from('<d',data,0x30)[0],candidate_depth=struct.unpack_from('<d',data,0xc0)[0]))
    geometry=None
    if metadata.get('geometry_inputs',False):
        if (metadata['phase'],metadata['edge'])!=('contacts','enter'):raise ValueError('Geometry input epoch')
        profile=unpack(r+0x1020,'<52f');materials=unpack(r+0x1248,'<Q')[0]
        if not 0x10000<=materials<0x800000000000 or materials%8:raise ValueError('Material pointer bounds')
        thickness=tuple(unpack(materials+(j+1)*0x1cf8+0x68,'<d')[0] for j in range(7))
        if not all(map(math.isfinite,(*profile,*thickness))) or any(t<0 for t in thickness):raise ValueError('Invalid geometry inputs')
        geometry=dict(runtime52=profile,material_thickness_68=thickness,material_pointer=hex(materials))
    return dict(active_count=active,contacts=contacts,raw_sha256=hashlib.sha256(raw).hexdigest(),geometry_inputs=geometry,
                boundary_sequence=metadata['boundary_sequence'],phase=metadata['phase'],edge=metadata['edge'])
