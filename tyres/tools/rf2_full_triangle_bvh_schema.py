"""Fresh decode for the bounded 40+32*N+504*48+504*2+72 oracle."""
import hashlib
import json
import math
import struct

from tyres.reconstruction.runtime_triangle_bvh import decode_nodes


INPUT_LABELS=('BVH container','BVH nodes','prepared segments','segment pool IDs',
              'triangle vertex 0','triangle vertex 1','triangle vertex 2')


def _ranges(meta,raw,labels,sizes):
    rows=meta.get('ranges')
    if not isinstance(rows,list) or len(rows)!=len(labels):raise ValueError('Range count')
    cursor=0
    for row,label,size in zip(rows,labels,sizes):
        if row.get('label')!=label or row.get('offset')!=cursor or row.get('size')!=size:
            raise ValueError('Range order/size')
        cursor+=size
    if cursor!=len(raw):raise ValueError('Range payload size')
    return rows


def decode_full_tree(meta,raw):
    if (meta.get('phase')!='full_tree_input' or len(raw)>90848 or len(raw)<40+32+504*50+72 or
        meta.get('total_bytes')!=len(raw) or hashlib.sha256(raw).hexdigest()!=meta.get('sha256')):
        raise ValueError('Full-tree phase/hash/byte budget')
    root=struct.unpack_from('<Q',raw,0)[0];count=struct.unpack_from('<I',raw,8)[0]
    segment_base=struct.unpack_from('<Q',raw,16)[0];mapping=struct.unpack_from('<Q',raw,32)[0]
    if not 1<=count<=2048 or meta.get('node_count')!=count:
        raise ValueError('BVH node count')
    total=40+count*32+504*48+504*2+72
    if len(raw)!=total:raise ValueError('Exact full-tree payload size')
    for pointer,size,align in ((root,count*32,8),(segment_base,504*48,8),(mapping,504*2,2)):
        if pointer<0x10000 or pointer+size>=0x800000000000 or pointer%align:
            raise ValueError('Full-tree pointer bound')
    positions=meta.get('positions');indices=meta.get('vertex_indices')
    if (not isinstance(positions,list) or len(positions)!=3 or not isinstance(indices,list) or len(indices)!=3 or
        any(type(i) is not int or i<0 or i>0xffffffff for i in indices)):
        raise ValueError('Triangle vertex metadata')
    allocation=int(meta['vertex_allocation'],16)
    if allocation<0x10000 or allocation>=0x800000000000:raise ValueError('Vertex allocation bound')
    sizes=[40,count*32,504*48,504*2,24,24,24]
    rows=_ranges(meta,raw,INPUT_LABELS,sizes)
    addresses=[root,segment_base,mapping]
    if (int(rows[0]['address'],16)!=int(meta['runtime'],16)+0xde8 or
        [int(rows[i]['address'],16) for i in (1,2,3)]!=addresses):
        raise ValueError('Container pointer provenance')
    for j in range(3):
        address=int(positions[j],16)
        if (address!=allocation+indices[j]*64+24 or address>=0x800000000000-24 or
            int(rows[4+j]['address'],16)!=address):
            raise ValueError('Vertex pointer provenance')
    nodes=decode_nodes(raw[40:40+count*32],count)
    cursor=40+count*32
    segments=[]
    for j in range(504):
        values=struct.unpack_from('<6d',raw,cursor+j*48)
        # Unvisited slots need not be meaningful; the comparator gates visited ones.
        segments.append((values[:3],values[3:]))
    cursor+=504*48
    pool_ids=struct.unpack_from('<504H',raw,cursor);cursor+=504*2
    vertices=[struct.unpack_from('<3d',raw,cursor+j*24) for j in range(3)]
    if not all(math.isfinite(v) for row in vertices for v in row):raise ValueError('Nonfinite triangle vertex')
    return dict(phase='full_tree_input',ordinal=meta['ordinal'],triangle_count=meta['triangle_count'],
                primitive=meta['primitive'],vertices=tuple(vertices),node_count=count,
                root_address=root,segment_address=segment_base,map_address=mapping,
                nodes=nodes,segments=tuple(segments),pool_ids=pool_ids)


def compact_observation(decoded):
    result=dict(decoded)
    if result.get('input'):
        inp=dict(result['input'])
        for key in ('nodes','segments','pool_ids'):inp.pop(key,None)
        inp['segment_count']=504;inp['map_count']=504
        result['input']=inp
    return json.loads(json.dumps(result,allow_nan=False))
