"""Signed closed inner-surface volume, native ModMode1409a5b20."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class AirVolume:
    volume: float
    signed_six_volume: float
    sector_sums: tuple
    rim_volume: float


def air_volume(positions,inner_profile_x,*,section_count,layer_count,rim_volume,axisymmetric=False):
    """State flat order section/layer/profile; integrate layer0 only.

    Quads use nextsector sameprofile,nextsector nextprofile,samesector
    nextprofile. Bead closures use source inner-profile endpoint x on axis.
    Return signed surface volume minus explicit QSA+120 RimVolume.
    """
    positions=tuple(tuple(float(v) for v in p) for p in positions);xs=tuple(inner_profile_x)
    if any(not isinstance(v,int) or v<=0 for v in (section_count,layer_count)) or len(xs)<2:raise ValueError('Positive mesh dimensions with2+profile nodes required')
    if len(positions)!=section_count*layer_count*len(xs):raise ValueError('State dimension mismatch')
    if not math.isfinite(rim_volume) or any(not math.isfinite(v) for v in xs) or any(len(p)!=3 or not all(math.isfinite(v) for v in p) for p in positions):raise ValueError('Finite geometry required')
    n=len(xs)
    def point(section,profile):return positions[((section%section_count)*layer_count)*n+profile]
    accumulated=0.;trace=[]
    for section in range(1 if axisymmetric else section_count):
        for profile in range(n-1):
            a=point(section,profile);b=point(section+1,profile);c=point(section+1,profile+1);d=point(section,profile+1)
            accumulated=(a[0]*(b[2]*c[1]-b[1]*c[2])+a[1]*(b[0]*c[2]-c[0]*b[2])+
                         a[2]*(c[0]*b[1]-b[0]*c[1])+accumulated+
                         a[0]*(c[2]*d[1]-c[1]*d[2])+a[1]*(c[0]*d[2]-d[0]*c[2])+
                         a[2]*(d[0]*c[1]-c[0]*d[1]))
        a=point(section,0);b=point(section+1,0);c=point(section,n-1);d=point(section+1,n-1)
        zero_b=b[0]*0.;zero_c=c[0]*0.
        accumulated=((b[2]*xs[0]-zero_b)*a[1]+(b[1]*0.-b[2]*0.)*a[0]+(zero_b-b[1]*xs[0])*a[2]+
                     accumulated+(xs[-1]*c[2]-zero_c)*d[1]+(c[1]*0.-c[2]*0.)*d[0]+(zero_c-xs[-1]*c[1])*d[2])
        trace.append(accumulated)
    six_volume=accumulated*section_count if axisymmetric else accumulated
    return AirVolume(six_volume*0.16666666666666666-rim_volume,six_volume,tuple(trace),rim_volume)
