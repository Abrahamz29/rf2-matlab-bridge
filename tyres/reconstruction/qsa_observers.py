"""Native QSA measurement reductions, ModMode1409a56b0/5380/5860.

State positions are offsets30/38/40 and masses offset48 in b0-byte records.
Profile ring factors are source node+c0, repeated section/layer/profile order.
No equilibrium, mass generation or reference geometry is inferred here.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class CenterReduction:
    center: tuple
    total_weight: float
    weighted_position_sum: tuple
    weights: tuple


def _states(positions,masses):
    positions=tuple(tuple(float(v) for v in p) for p in positions)
    masses=tuple(float(v) for v in masses)
    if not positions or len(positions)!=len(masses):raise ValueError('Matching nonempty positions/masses required')
    if any(len(p)!=3 or not all(math.isfinite(v) for v in p) for p in positions):raise ValueError('Finite3D positions required')
    if any(not math.isfinite(v) or v<0 for v in masses):raise ValueError('Finite nonnegative masses required')
    return positions,masses


def ring_center(positions,masses,profile_factors,*,section_count,layer_count):
    """1409a56b0, with exposed numerator/denominator intermediates."""
    positions,masses=_states(positions,masses)
    factors=tuple(float(v) for v in profile_factors)
    if not factors or any(not math.isfinite(v) for v in factors):raise ValueError('Finite profile factors required')
    if any(not isinstance(n,int) or n<=0 for n in (section_count,layer_count)):raise ValueError('Positive section/layer counts required')
    if len(positions)!=section_count*layer_count*len(factors):raise ValueError('Flat state dimensions differ')
    weights=[];total=0.;x=0.;y=0.;z=0.
    for i,(position,mass) in enumerate(zip(positions,masses)):
        weight=factors[i%len(factors)]*mass
        weights.append(weight)
        total=total+weight
        x=x+weight*position[0];y=y+weight*position[1];z=z+weight*position[2]
    if total==0:raise ValueError('Zero ring-weight denominator')
    reciprocal=1./total
    center=(reciprocal*x,reciprocal*y,z*reciprocal)
    if not all(math.isfinite(v) for v in center):raise ValueError('Nonfinite ring center')
    return CenterReduction(center,total,(x,y,z),tuple(weights))


def _diagonal_inertia(positions,weights,center):
    if len(center)!=3 or not all(math.isfinite(v) for v in center):raise ValueError('Finite center required')
    ix=0.;iy=0.;iz=0.
    for position,weight in zip(positions,weights):
        dy=position[1]-center[1];dz=position[2]-center[2]
        dy=dy*dy;dz=dz*dz
        dx=position[0]-center[0];dx=dx*dx
        ix=(dy+dz)*weight+ix
        iz=iz+(dx+dy)*weight
        iy=iy+(dx+dz)*weight
    return (ix,iy,iz)


def ring_inertia(positions,masses,profile_factors,*,section_count,layer_count):
    """1409a5380 diagonal inertia about its own native ring center."""
    positions,masses=_states(positions,masses)
    reduction=ring_center(positions,masses,profile_factors,section_count=section_count,layer_count=layer_count)
    return _diagonal_inertia(positions,reduction.weights,reduction.center)


def total_center(positions,masses):
    """1409a5a20 ordinary mass-weighted center of all flat state records."""
    positions,masses=_states(positions,masses)
    return ring_center(positions,masses,(1.,),section_count=len(positions),layer_count=1)


def total_inertia(positions,masses,*,native_total_center=None):
    """1409a5860, with native1409a5a20 total center unless explicitly supplied."""
    positions,masses=_states(positions,masses)
    if native_total_center is None:native_total_center=total_center(positions,masses).center
    return _diagonal_inertia(positions,masses,native_total_center)


@dataclass(frozen=True)
class RotationReduction:
    rotation: tuple
    weighted_angle_sums: tuple
    weight_sums: tuple
    reference_positions: tuple
    wrapped_angle_differences: tuple


def ring_rotation(positions,masses,profile_factors,inner_geometry,outer_geometry,*,section_count,layer_count,
                  atan2_fn=None,sin_cos_fn=None):
    """1400b6840, atan2 argument order confirmed in retained assembly.

    Three separately weighted projected angle differences; this is not a
    rigid-body rotation fit, quaternion or general Euler-angle extraction.
    Optional callbacks select the exact CRT atan2 and paired sin/cos path;
    omitted callbacks retain the historical Python math behavior.
    """
    if atan2_fn is None:atan2_fn=math.atan2
    if sin_cos_fn is None:sin_cos_fn=lambda angle:(math.sin(angle),math.cos(angle))
    if not callable(atan2_fn) or not callable(sin_cos_fn):raise ValueError('Callable ring trig backend required')
    positions,masses=_states(positions,masses)
    factors=tuple(profile_factors)
    center=ring_center(positions,masses,factors,section_count=section_count,layer_count=layer_count)
    inner=tuple(tuple(float(v) for v in p) for p in inner_geometry)
    outer=tuple(tuple(float(v) for v in p) for p in outer_geometry)
    if len(inner)!=len(factors) or len(outer)!=len(inner):raise ValueError('Reference profile sizes differ')
    if any(len(p)!=2 or not all(math.isfinite(v) for v in p) for p in inner+outer):raise ValueError('Finite reference coordinate pairs required')
    numerator=[0.]*3;denominator=[0.]*3;references=[];differences=[]
    inv_sections=1./section_count
    for section in range(section_count):
        angle=(section*6.283185307179586)*inv_sections
        sine,cosine=sin_cos_fn(angle)
        for layer in range(layer_count):
            fraction=0. if layer_count==1 else layer/(layer_count-1)
            for profile,(a,b) in enumerate(zip(inner,outer)):
                i=((section*layer_count+layer)*len(inner)+profile)
                radial=(b[1]-a[1])*fraction+a[1]
                reference=((b[0]-a[0])*fraction+a[0],radial*cosine,radial*sine)
                current=tuple(v-c for v,c in zip(positions[i],center.center))
                # x-axis: atan2(z,y); y-axis: atan2(x,z); z-axis: atan2(y,x).
                delta=[]
                for axis,(first,second) in enumerate(((2,1),(0,2),(1,0))):
                    difference=atan2_fn(current[first],current[second])-atan2_fn(reference[first],reference[second])
                    if difference>=math.pi:difference=difference-2.*math.pi
                    elif difference < -math.pi:difference=difference+2.*math.pi
                    # Native square/add order follows z²+y², z²+x², y²+x².
                    p,q=((2,1),(2,0),(1,0))[axis]
                    radius=(math.sqrt(current[p]*current[p]+current[q]*current[q])+
                            math.sqrt(reference[p]*reference[p]+reference[q]*reference[q]))*.5
                    weight=radius*radius*center.weights[i]
                    denominator[axis]=denominator[axis]+weight
                    numerator[axis]=numerator[axis]+weight*difference
                    delta.append(difference)
                references.append(reference);differences.append(tuple(delta))
    if any(value==0 for value in denominator):raise ValueError('Zero projected rotation weight')
    return RotationReduction(tuple(n/d for n,d in zip(numerator,denominator)),tuple(numerator),tuple(denominator),tuple(references),tuple(differences))


def observe_ring(positions,masses,profile_factors,inner_geometry,outer_geometry,*,section_count,layer_count,
                 atan2_fn=None,sin_cos_fn=None):
    """Build the exact RingObservation interface consumed by qsa_compliance."""
    try:
        from .qsa_compliance import RingObservation
    except ImportError:
        from qsa_compliance import RingObservation
    positions=tuple(positions);masses=tuple(masses);profile_factors=tuple(profile_factors)
    options=dict(section_count=section_count,layer_count=layer_count)
    center=ring_center(positions,masses,profile_factors,**options)
    rotation=ring_rotation(positions,masses,profile_factors,inner_geometry,outer_geometry,
                           atan2_fn=atan2_fn,sin_cos_fn=sin_cos_fn,**options)
    return RingObservation(center.center,rotation.rotation)
