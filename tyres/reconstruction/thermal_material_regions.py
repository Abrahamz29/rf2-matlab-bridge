"""Nine-region scalar descriptor integration from Dedicated 0x1404f2cb0.

Geometry0 is native node +0/+8; geometry_e8 is +e8/+f0. Both are
explicit: this module does not infer the latter from TGM Geometry. Optional
float response arrays at descriptor+a8 are outside this implementation.
MaterialTable axis options belong to the caller; its clamping defaults are
not evidence of the native material-table constructor defaults.
"""
from dataclasses import dataclass
import math
try:
    from .qsa_material import MaterialTable
    from .runtime_table import NodeSample, find_tread_crossings
except ImportError:
    from qsa_material import MaterialTable
    from runtime_table import NodeSample, find_tread_crossings

REFERENCE_TEMPERATURE_K = 298.15
SCALAR_OFFSETS = tuple(range(0x10, 0x98, 8))


@dataclass(frozen=True)
class MaterialNode:
    thickness: float
    tread_depth: float
    bulk: MaterialTable
    tread: MaterialTable
    conductivity_multipliers: tuple


@dataclass(frozen=True)
class ArcContribution:
    half: int
    segment: int
    midpoint_fraction: float
    length: float
    interpolated_values: tuple
    running_integrals: tuple


@dataclass(frozen=True)
class ThermalRegion:
    index: int  # -1 left sidewall; 0..6 tread; 7 right sidewall
    center: NodeSample
    width_e8: float  # descriptor+98
    width0: float  # descriptor+a0, integration measure
    integrals: tuple
    values: tuple  # descriptor offsets10..90, eight-byte stride
    contributions: tuple

    @property
    def scalar_fields(self):
        return dict(zip(SCALAR_OFFSETS, self.values))


def _lengths(points):
    points = tuple(tuple(float(v) for v in p) for p in points)
    if len(points)<2 or any(len(p)!=2 or not all(math.isfinite(v) for v in p) for p in points):
        raise ValueError('At least two finite coordinate pairs required')
    lengths = tuple(math.sqrt((b[0]-a[0])**2+(b[1]-a[1])**2) for a,b in zip(points,points[1:]))
    if any(v<=0 for v in lengths):
        raise ValueError('Zero-length segments are outside the admitted geometry domain')
    return lengths


def _widths(lengths,left,right):
    il,ir=int(left),int(right)
    lp=(left-il)*lengths[il];rp=(right-ir)*lengths[ir]
    middle=rp-lp
    for value in lengths[il:ir]:middle=middle+value
    start=lp
    for value in lengths[:il]:start=start+value
    end=-rp
    for value in lengths[ir:]:end=end+value
    return (start,)+(middle*(1.0/7.0),)*7+(end,)


def integrate_material_regions(geometry0,geometry_e8,nodes,*,crossings=None,camber_limit_radians=None):
    """Integrate17 scalar fields using native two-half-cell midpoint traversal.

    Provide independently established fractional crossings, or the native
    camber-limit angle. Centers share the algorithm of runtime_table, while
    integration must retain every segment/half-cell split. No float32 output
    response-table integration or thermal time stepping is performed.
    """
    geometry0=tuple(geometry0);geometry_e8=tuple(geometry_e8);nodes=tuple(nodes)
    lengths=_lengths(geometry0);other_lengths=_lengths(geometry_e8)
    if len(nodes)!=len(geometry0) or len(geometry_e8)!=len(nodes):raise ValueError('Node counts differ')
    if (crossings is None)==(camber_limit_radians is None):raise ValueError('Supply crossings or camber limit exclusively')
    if crossings is None:crossings=find_tread_crossings(geometry0,camber_limit_radians)
    if len(crossings)!=2 or not all(math.isfinite(v) for v in crossings):raise ValueError('Invalid crossings')
    last=len(nodes)-1
    left,right=(min(max(float(v),1e-9),last-1e-9) for v in crossings)
    if right<=left:raise ValueError('Crossings must be ordered')
    widths=_widths(lengths,left,right);other_widths=_widths(other_lengths,left,right)
    node_values=[]
    for node in nodes:
        scalars=(node.thickness,node.tread_depth,*node.conductivity_multipliers)
        if len(node.conductivity_multipliers)!=3 or not all(math.isfinite(v) for v in scalars):raise ValueError('Invalid material node scalars')
        bulk=node.bulk.sample(REFERENCE_TEMPERATURE_K).values
        tread=node.tread.sample(REFERENCE_TEMPERATURE_K).values
        node_values.append((node.thickness-node.tread_depth,*bulk,
                            *(bulk[5]*v for v in node.conductivity_multipliers),node.tread_depth,*tread))
    index=0;fraction=0.;regions=[]
    for region_index,(width,other_width) in enumerate(zip(widths,other_widths)):
        integrals=[0.]*17;trace=[];center=None
        for half in range(2):
            distance=width*.5
            while True:
                if index>=len(lengths):raise ValueError('Arc traversal exceeded geometry')
                remaining=(1.-fraction)*lengths[index]
                taken=min(distance,remaining)
                step=(taken/remaining)*(1.-fraction) if remaining>0 else 0.
                midpoint=step*.5+fraction
                values=tuple((b-a)*midpoint+a for a,b in zip(node_values[index],node_values[index+1]))
                integrals=[v*taken+s for v,s in zip(values,integrals)]
                trace.append(ArcContribution(half,index,midpoint,taken,values,tuple(integrals)))
                if distance<=remaining:
                    fraction=fraction+step
                    if half==0:center=NodeSample(index,fraction)
                    break
                distance=distance-remaining;index+=1;fraction=0.
                # Native stops at the final segment. Floating-point residuals
                # can exceed its endpoint; reject rather than silently extend.
                if index==len(lengths):
                    if region_index==8 and half==1 and distance<=1e-12*sum(lengths):break
                    raise ValueError('Arc traversal exceeded geometry')
        reciprocal=1./width
        regions.append(ThermalRegion(region_index-1,center,other_width,width,tuple(integrals),
                                     tuple(v*reciprocal for v in integrals),tuple(trace)))
    return tuple(regions)
