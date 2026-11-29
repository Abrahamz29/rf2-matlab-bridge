"""Finite aab010 BVH traversal before the already isolated segment kernel.

Source: retained Mod Mode RVA aab16a..aab3a6 and aab86d..aab958.
Nodes are 32 bytes: six float32 AABB bounds, uint32 leaf count, and a final
word used as uint32 segment start or signed int32 second-child byte offset.
Only well-formed bounded trees and finite nondegenerate triangles are admitted.
"""
from dataclasses import dataclass
import math
import struct
from .runtime_triangle_segment import triangle_segment_candidate


@dataclass(frozen=True)
class BvhNode:
    low: tuple[float,float,float]
    high: tuple[float,float,float]
    leaf_count: int
    tail_word: int


def decode_nodes(raw, count):
    if type(count) is not int or not 1<=count<=2048 or len(raw)!=count*32:
        raise ValueError('Bounded 32-byte node array required')
    nodes=[]
    for i in range(count):
        fields=struct.unpack_from('<6fII',raw,i*32)
        low=fields[:3];high=fields[3:6]
        if not all(math.isfinite(x) for x in (*low,*high)) or any(a>b for a,b in zip(low,high)):
            raise ValueError('Finite ordered node AABB required')
        nodes.append(BvhNode(low,high,fields[6],fields[7]))
    return tuple(nodes)


def _float32(value):
    try:return struct.unpack('<f',struct.pack('<f',value))[0]
    except OverflowError as error:raise ValueError('Triangle coordinate outside float32 range') from error


def _plane(vertices):
    a,b,c=vertices
    e=tuple(b[i]-a[i] for i in range(3))
    f=tuple(c[i]-a[i] for i in range(3))
    n=(f[1]*e[2]-f[2]*e[1],f[2]*e[0]-f[0]*e[2],f[0]*e[1]-f[1]*e[0])
    if n==(0.,0.,0.) or not all(math.isfinite(x) for x in n):
        raise ValueError('Nondegenerate finite triangle required')
    plane=(n[1]*a[1]+n[0]*a[0])+n[2]*a[2]
    if not math.isfinite(plane):raise ValueError('Finite triangle plane required')
    return n,plane


def _interval(node,normal):
    nx,ny,nz=normal
    xp=xn=yp=yn=zp=zn=0.0
    if nx>0:xp=nx
    else:xn=nx
    if ny>0:yp=ny
    else:yn=ny
    if nz>0:zp=nz
    else:zn=nz
    low,high=node.low,node.high
    # SSE add order at aab893..aab8d9 and aab8e4..aab936.
    minimum=(((((low[1]*yp+low[0]*xp)+low[2]*zp)+high[0]*xn)+high[1]*yn)+high[2]*zn)
    maximum=(((((low[1]*yn+low[0]*xn)+low[2]*zn)+high[0]*xp)+high[1]*yp)+high[2]*zp)
    return minimum,maximum


def traverse_triangle_bvh(vertices,nodes,*,segment_capacity=504):
    """Return leaf segments in native first-child-first DFS order and trace.

    AABB checks apply to every visited node. Plane-interval checks apply only
    to internal nodes; the leaf path immediately tests individual segments.
    This function does not infer the native tree, segment endpoints or ID map.
    """
    if len(vertices)!=3 or any(len(v)!=3 for v in vertices) or not all(math.isfinite(x) for v in vertices for x in v):
        raise ValueError('Three finite triangle vertices required')
    if type(segment_capacity) is not int or not 1<=segment_capacity<=504 or not 1<=len(nodes)<=2048:
        raise ValueError('Bounded tree/segment capacity required')
    if any(not isinstance(node,BvhNode) or len(node.low)!=3 or len(node.high)!=3 or
           type(node.leaf_count) is not int or type(node.tail_word) is not int or
           not 0<=node.leaf_count<=0xffffffff or not 0<=node.tail_word<=0xffffffff or
           not all(math.isfinite(x) for x in (*node.low,*node.high)) or
           any(a>b for a,b in zip(node.low,node.high)) for node in nodes):
        raise ValueError('Valid finite nodes required')
    normal,plane=_plane(vertices)
    triangle_low=tuple(_float32(min(v[i] for v in vertices)) for i in range(3))
    triangle_high=tuple(_float32(max(v[i] for v in vertices)) for i in range(3))
    pending=[0];seen=set();trace=[];segments=[]
    while pending:
        index=pending.pop()
        if not 0<=index<len(nodes) or index in seen:raise ValueError('Malformed BVH child or repeated node')
        seen.add(index);node=nodes[index]
        if any(node.low[i]>triangle_high[i] or node.high[i]<triangle_low[i] for i in range(3)):
            trace.append((index,'aabb_reject'));continue
        if node.leaf_count:
            start=node.tail_word
            if node.leaf_count>segment_capacity or start+node.leaf_count>segment_capacity:
                raise ValueError('Leaf segment range')
            trace.append((index,'leaf'))
            segments.extend(range(start,start+node.leaf_count))
            continue
        minimum,maximum=_interval(node,normal)
        if not math.isfinite(minimum) or not math.isfinite(maximum):raise ValueError('Finite plane interval required')
        if minimum>plane:trace.append((index,'plane_min_reject'));continue
        if maximum<plane:trace.append((index,'plane_max_reject'));continue
        offset=struct.unpack('<i',struct.pack('<I',node.tail_word))[0]
        if offset%32 or offset==0:
            raise ValueError('Unaligned/self second child')
        first=index+1;second=index+offset//32
        if first>=len(nodes) or not 0<=second<len(nodes) or second==first:
            raise ValueError('Child outside bounded node array')
        trace.append((index,'internal'))
        pending.append(second)  # Native stores second child, visits first.
        pending.append(first)
    return dict(segment_indices=tuple(segments),trace=tuple(trace),
                triangle_aabb=(triangle_low,triangle_high),plane_normal=normal,plane_constant=plane)


def candidates_from_bvh(vertices,nodes,segments,pool_ids):
    """Compose traversed segments with the separately validated leaf kernel."""
    if len(segments)!=len(pool_ids) or not 1<=len(segments)<=504:
        raise ValueError('Bounded segment allocation and ID map required')
    traversal=traverse_triangle_bvh(vertices,nodes,segment_capacity=len(segments))
    candidates=[]
    for index in traversal['segment_indices']:
        start,end=segments[index]
        candidate=triangle_segment_candidate(vertices,start,end,pool_ids[index])
        if candidate is not None:candidates.append(candidate)
    return dict(**traversal,candidates=tuple(candidates))
