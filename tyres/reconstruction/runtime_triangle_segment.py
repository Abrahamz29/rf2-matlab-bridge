"""Finite, nondegenerate aab010 leaf kernel; excludes BVH traversal/allocation.

Instruction evidence: retained modmode.analysis.pe, RVAs aab083..aab848.
Binary64 operations are written separately to preserve SSE grouping (no FMA).
"""
import math


def _dot_yxz(a, b):
    return (a[1]*b[1] + a[0]*b[0]) + a[2]*b[2]


def triangle_segment_candidate(vertices, start, end, pool_index):
    """One prepared leaf segment. Returns None on native halfspace rejection.

The caller must provide the native mapped uint16 pool ID. Nonfinite,
degenerate and coplanar segments are outside this bounded reconstruction.
"""
    if len(vertices)!=3 or any(len(v)!=3 for v in (*vertices,start,end)):
        raise ValueError('Three vertices and two xyz endpoints required')
    if not all(math.isfinite(x) for v in (*vertices,start,end) for x in v):
        raise ValueError('Finite geometry required')
    if type(pool_index) is not int or not 0<=pool_index<=65535:
        raise ValueError('Mapped uint16 pool ID required')
    a,b,c=vertices
    e=tuple(b[i]-a[i] for i in range(3))
    f=tuple(c[i]-a[i] for i in range(3))
    n=(f[1]*e[2]-f[2]*e[1], f[2]*e[0]-f[0]*e[2], f[0]*e[1]-f[1]*e[0])
    square=(n[1]*n[1]+n[0]*n[0])+n[2]*n[2]
    if square==0 or not math.isfinite(square):
        raise ValueError('Nondegenerate bounded triangle required')
    plane=_dot_yxz(n,a)
    edot=(end[0]*n[0]+end[1]*n[1])+end[2]*n[2]
    if edot>plane:return None
    sdot=_dot_yxz(start,n)
    if sdot<plane:return None
    if sdot==edot:raise ValueError('Coplanar division is outside finite kernel')
    t=(sdot-plane)/(sdot-edot)
    p=((end[0]-start[0])*t+start[0],
       start[1]+(end[1]-start[1])*t,
       start[2]+(end[2]-start[2])*t)
    # Three inward edge halfspaces, aab48d..aab6f4; equality admitted.
    q=(e[1]*n[2]-e[2]*n[1], e[2]*n[0]-e[0]*n[2], e[0]*n[1]-e[1]*n[0])
    if _dot_yxz(q,p)-_dot_yxz(q,a)<0:return None
    q=(f[2]*n[1]-f[1]*n[2], f[0]*n[2]-f[2]*n[0], f[1]*n[0]-f[0]*n[1])
    if _dot_yxz(q,p)-_dot_yxz(q,a)<0:return None
    g=tuple(c[i]-b[i] for i in range(3))
    q=(g[1]*n[2]-n[1]*g[2], n[0]*g[2]-g[0]*n[2], g[0]*n[1]-g[1]*n[0])
    if _dot_yxz(q,p)-_dot_yxz(q,b)<0:return None
    inverse=1.0/math.sqrt(square)
    unit=tuple(x*inverse for x in n)
    depth=((p[1]-end[1])*unit[1]+unit[0]*(p[0]-end[0]))+(p[2]-end[2])*unit[2]
    return dict(pool_index=pool_index,depth=depth,point=p,normal=unit)
