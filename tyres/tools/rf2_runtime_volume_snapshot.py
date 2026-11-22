"""Bounded prepared-volume reader; caller must first gate source/profile/idle.

Uses only the caller's read(address,size,label) callback. No process access,
scanning, allocation discovery or writes are performed here.
"""
import hashlib
import math
import struct


def read_runtime_volume_lookup(read, runtime):
    def exact(address,size,label):
        if not 0x10000<=address<0x800000000000 or address+size>0x800000000000:
            raise ValueError('Volume read outside admitted user address range')
        data=read(address,size,label)
        if len(data)!=size:raise ValueError('Short prepared-volume read')
        return data
    def unpack(address,fmt,label):
        return struct.unpack(fmt,exact(address,struct.calcsize(fmt),label))
    if type(runtime) is not int or runtime%8:raise ValueError('Aligned runtime pointer required')
    nodes=unpack(runtime+0x11a8,'<I','volume descriptor node count')[0]
    if nodes!=7:raise ValueError('Prepared volume capture requires seven runtime nodes')
    table_pointer=unpack(runtime+0x11b0,'<Q','prepared volume table pointer')[0]
    if table_pointer<0x10000 or table_pointer%4:raise ValueError('Invalid prepared volume table pointer')
    axes=[];headers=[];payloads=[];grid=1
    for offset in (0x1130,0x1158,0x1180):
        header=exact(runtime+offset,40,'volume axis descriptor '+hex(offset))
        begin,end,capacity=struct.unpack_from('<3Q',header)
        if not 0x10000<=begin<=end<=capacity<0x800000000000 or begin%8 or (end-begin)%16 or (capacity-begin)%16:
            raise ValueError('Invalid prepared volume axis vector')
        count=(end-begin)//16
        if not 1<=count<=4096 or (capacity-begin)//16>4096:
            raise ValueError('Volume axis exceeds offline4096 record ceiling')
        grid*=count
        if grid>4096:raise ValueError('Volume grid exceeds offline4096 condition ceiling')
        raw=exact(begin,count*16,'volume axis records '+hex(offset))
        values=struct.unpack('<'+str(count*2)+'d',raw)
        records=tuple(zip(values[::2],values[1::2]))
        policy=struct.unpack_from('<4f',header,24)
        if not all(map(math.isfinite,(*values,*policy))):raise ValueError('Nonfinite volume axis')
        if any(a[0]>=b[0] for a,b in zip(records,records[1:])):raise ValueError('Volume axis is not strictly increasing')
        axes.append(dict(runtime_offset=hex(offset),records=records,boundary_policy=policy))
        headers.append((offset,header));payloads.append((begin,raw))
    stride=(nodes+6)*16
    raw_table=exact(table_pointer,grid*stride,'prepared volume full52 table')
    words=struct.unpack('<'+str(grid*52)+'f',raw_table)
    if not all(map(math.isfinite,words)):raise ValueError('Nonfinite prepared volume table')
    if unpack(runtime+0x11a8,'<I','volume node count revalidation')[0]!=nodes or unpack(runtime+0x11b0,'<Q','volume pointer revalidation')[0]!=table_pointer:
        raise RuntimeError('Volume table identity changed during capture')
    for offset,header in headers:
        if exact(runtime+offset,40,'volume axis descriptor revalidation')!=header:
            raise RuntimeError('Volume axis descriptor changed during capture')
    for begin,raw in payloads:
        if exact(begin,len(raw),'volume axis records revalidation')!=raw:
            raise RuntimeError('Volume axis records changed during capture')
    if exact(table_pointer,len(raw_table),'volume table revalidation')!=raw_table:
        raise RuntimeError('Volume table contents changed during capture')
    return dict(node_count=nodes,condition_count=grid,stride_bytes=stride,axes=axes,
                table_pointer=hex(table_pointer),table=tuple(words[i:i+52] for i in range(0,len(words),52)),
                table_sha256=hashlib.sha256(raw_table).hexdigest(),
                limitations=['Caller must establish source/profile and idle gates before invocation',
                             '4096 conditions/capacity is an offline ceiling, not a native maximum',
                             'Raw table allocation has no proven end pointer; exact size is derived from bounded axes and stride',
                             'Revalidation detects observed changes; this is not an atomic process snapshot'])
