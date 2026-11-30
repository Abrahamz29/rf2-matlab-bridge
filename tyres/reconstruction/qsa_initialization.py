"""Verified portions of Dedicated0x1404f0350 QSA initialization.

This builds geometry/connectivity and finalizes already accumulated link slots.
It does not derive material/ply stiffnesses or bulk-element masses.
"""
from dataclasses import dataclass
import math
try:
    from .qsa_native_crt_trig import sin_cos as section_sin_cos
except ImportError:
    from qsa_native_crt_trig import sin_cos as section_sin_cos


@dataclass(frozen=True)
class MeshNode:
    section: int
    layer: int
    profile: int
    position: tuple
    neighbors: tuple


def build_mesh(inner_geometry,outer_geometry,*,section_count,layer_count):
    """Native flat index=((section*layers+layer)*profile_count+profile).

    Eight neighbor slots follow clockwise same-layer stencil: next section,
    next section/next profile, next profile, previous section/next profile,
    previous section, previous section/previous profile, previous profile,
    next section/previous profile. Missing profile neighbors are None.
    """
    inner=tuple(tuple(float(v) for v in p) for p in inner_geometry)
    outer=tuple(tuple(float(v) for v in p) for p in outer_geometry)
    if len(inner)!=len(outer) or len(inner)<2:raise ValueError('Matching profiles with at least2 nodes required')
    if any(len(p)!=2 or not all(math.isfinite(v) for v in p) for p in inner+outer):raise ValueError('Finite geometry pairs required')
    if not isinstance(section_count,int) or section_count<3:raise ValueError('At least3 circumference sections required offline')
    if not isinstance(layer_count,int) or layer_count<1:raise ValueError('Positive layer_count required')
    count=len(inner)
    def index(s,l,n):return ((s%section_count)*layer_count+l)*count+n
    nodes=[]
    for section in range(section_count):
        angle=(section*6.283185307179586)/section_count
        sine,cosine=section_sin_cos(angle)
        for layer in range(layer_count):
            t=0.0 if layer_count==1 else layer/(layer_count-1)
            for profile,(a,b) in enumerate(zip(inner,outer)):
                radial=(b[1]-a[1])*t+a[1]
                pos=((b[0]-a[0])*t+a[0],radial*cosine,radial*sine)
                stencil=[(1,0),(1,1),(0,1),(-1,1),(-1,0),(-1,-1),(0,-1),(1,-1)]
                neighbors=tuple(index(section+ds,layer,profile+dn) if 0<=profile+dn<count else None for ds,dn in stencil)
                nodes.append(MeshNode(section,layer,profile,pos,neighbors))
    return tuple(nodes)


def surface_quads(nodes):
    """Return ordered(A,B,C,D) quads consumed by pressure_quad, on every layer.

    Caller chooses the native inner/outer boundary layers and signed pressures.
    No interlayer bulk-element connectivity is inferred from these quads.
    """
    return tuple((i,node.neighbors[0],node.neighbors[1],node.neighbors[2])
                 for i,node in enumerate(nodes) if node.neighbors[2] is not None)


def bulk_cells(*,profile_count,section_count,layer_count):
    """ModMode9917e0 eight-node ordering passed to998710, section/layer/profile.

    Within each sector: lower-layer n,n+1 then upper-layer n,n+1;
    repeat those four nodes in the next sector, wrapping at section_count.
    """
    if any(not isinstance(v,int) or v<1 for v in (profile_count,section_count,layer_count)):
        raise ValueError('Positive integer dimensions required')
    def node(s,l,n):return ((s%section_count)*layer_count+l)*profile_count+n
    return tuple(tuple(node(s+ds,l+dl,n+dn) for ds,dl,dn in
                       ((0,0,0),(0,0,1),(0,1,0),(0,1,1),(1,0,0),(1,0,1),(1,1,0),(1,1,1)))
                 for s in range(section_count) for l in range(layer_count-1) for n in range(profile_count-1))


@dataclass(frozen=True)
class FinalLink:
    tension_stiffness: float
    compression_stiffness: float
    bypass_transition: bool
    damping: float
    reduced_mass: float
    rest_length_a: float
    rest_length_b: float


def finalize_link(tension_a,tension_b,compression_a,compression_b,mass_a,mass_b,
                  rest_length_a,rest_length_b,reference_sum_a,reference_sum_b,
                  current_sum_a,current_sum_b):
    """Native pairing of eight per-profile accumulated slots into shared links.

    Coefficient source units remain caller responsibilities; reference/current
    sums are native+0x120/+0x128 accumulators, not guessed temperatures.
    """
    values=(tension_a,tension_b,compression_a,compression_b,mass_a,mass_b,
            rest_length_a,rest_length_b,reference_sum_a,reference_sum_b,current_sum_a,current_sum_b)
    if not all(math.isfinite(v) for v in values):raise ValueError('Finite coefficients required')
    if min(mass_a,mass_b)<=0 or min(tension_a,tension_b,compression_a,compression_b,rest_length_a,rest_length_b)<0:raise ValueError('Positive masses/nonnegative coefficients required')
    tension=tension_b+tension_a
    compression=compression_a+compression_b
    bypass=abs(tension-compression)<(abs(compression)+abs(tension)+1e-16)*1e-8
    reduced=1.0/(1.0/mass_b+1.0/mass_a)
    damping=(math.sqrt(tension/reduced)*reduced)*2.0
    denominator=reference_sum_b+reference_sum_a
    if denominator==0:factor=1.0
    else:
        ratio=(current_sum_b+current_sum_a)/denominator
        if ratio<0:raise ValueError('Negative native fractional-power argument')
        factor=math.pow(ratio,1.0/3.0)
    return FinalLink(tension,compression,bypass,damping,reduced,factor*rest_length_a,factor*rest_length_b)
