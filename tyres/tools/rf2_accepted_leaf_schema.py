"""Offline validation of the opt-in fixed 40 + N*82 accepted-leaf payload."""
import hashlib
import math
import struct


def decode_leaves(meta,raw,candidates):
    n=meta['record_count']
    if type(n) is not int or not 0<=n<=504 or len(raw)!=40+n*82 or meta['total_bytes']!=len(raw):
        raise ValueError('Leaf byte/count bound')
    if meta['phase']!='accepted_leaves' or hashlib.sha256(raw).hexdigest()!=meta['sha256']:
        raise ValueError('Leaf phase/hash')
    if len(meta['rows'])!=n or len(candidates)!=n:raise ValueError('Partial leaf output')
    root=struct.unpack_from('<Q',raw)[0];nodes=struct.unpack_from('<I',raw,8)[0]
    segments,forward,mapping=struct.unpack_from('<3Q',raw,16)
    def pointer(p,size,alignment=1):
        if p<0x10000 or p+size>=0x800000000000 or p%alignment:raise ValueError('Pointer bound')
    if not 1<=nodes<=2048:raise ValueError('Node count bound')
    pointer(root,nodes*32,8);pointer(segments,504*48,8);pointer(mapping,504*2,2)
    output=[]
    for i,row in enumerate(meta['rows']):
        offset=40+i*82
        leaf=int(row['leaf'],16);segment=int(row['segment'],16);id_address=int(row['id_address'],16)
        count,start=struct.unpack_from('<2I',raw,offset+24);j=row['local_ordinal'];index=row['index']
        if leaf<root or leaf>=root+nodes*32 or (leaf-root)%32:raise ValueError('Node membership')
        if type(j) is not int or type(index) is not int or not 1<=count<=504 or start+count>504 or not 0<=j<count or index!=start+j:
            raise ValueError('Segment index bound')
        if segment!=segments+index*48 or id_address!=mapping+index*2:raise ValueError('Source pointer derivation')
        values=struct.unpack_from('<6d',raw,offset+32);pool_id=struct.unpack_from('<H',raw,offset+80)[0]
        if not all(map(math.isfinite,values)) or pool_id>=504:raise ValueError('Endpoint/pool bound')
        if candidates[i]['pool_index']!=pool_id:raise ValueError('Leaf output order')
        output.append(dict(segment_index=index,pool_index=pool_id,start=values[:3],end=values[3:]))
    return output
