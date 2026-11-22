"""Native-evidenced interpolation primitives; accepts prepared runtime tables only.

Dedicated SHA256 694a10e444e20a51f10c125c3cdd744c0c68426b1746ba992a013590e6099b66.
Source-to-runtime table generation is NOT implemented here. See
references/rf2-reconstruction/dedicated-evidence-index.json.
"""
from bisect import bisect_right
from dataclasses import dataclass
import math
import struct


def f32(value):
    try:
        return struct.unpack('<f', struct.pack('<f', value))[0]
    except OverflowError:
        return math.copysign(math.inf, value)


@dataclass(frozen=True)
class Axis:
    """0x140093cd0; strictly increasing finite values, explicit float32 limits."""
    values: tuple
    low_scale: float = 1.0
    low_min: float = 0.0
    high_scale: float = 1.0
    high_max: float = 1.0

    def __post_init__(self):
        values=tuple(float(v) for v in self.values)
        if not values or not all(math.isfinite(v) for v in values):
            raise ValueError('Axis must be nonempty and finite')
        if any(a >= b for a,b in zip(values,values[1:])):
            raise ValueError('Axis must be strictly increasing')
        object.__setattr__(self,'values',values)
        for name in ['low_scale','low_min','high_scale','high_max']:
            value=f32(getattr(self,name))
            if not math.isfinite(value):raise ValueError('Nonfinite extrapolation parameter')
            object.__setattr__(self,name,value)

    def interval(self,x):
        if not math.isfinite(x):raise ValueError('Nonfinite query')
        if len(self.values)==1:return -1,0.0
        i=min(max(bisect_right(self.values,x)-1,0),len(self.values)-2)
        fraction=(x-self.values[i])*(1.0/(self.values[i+1]-self.values[i]))
        if fraction<0:fraction=max(self.low_min,self.low_scale*fraction)
        elif fraction>1:fraction=min(self.high_max,(fraction-1)*self.high_scale+1)
        return i,fraction


def corners(axes, query):
    """Pressure slowest, rotation fastest; native weight operation ordering."""
    if len(axes)!=3 or len(query)!=3:raise ValueError('Exactly three axes/query values required')
    intervals=[axis.interval(x) for axis,x in zip(axes,query)]
    p,t,r=[pair[1] for pair in intervals]
    a=(1-t)*(1-p);b=(1-p)*t;c=(1-t)*p
    weights=[a*(1-r),a*r,b*(1-r),b*r,c*(1-r),c*r,t*p*(1-r),t*p*r]
    indices=[]
    for dp,dt,dr in [(0,0,0),(0,0,1),(0,1,0),(0,1,1),(1,0,0),(1,0,1),(1,1,0),(1,1,1)]:
        ip,it,ir=[max(i,0)+(d if i>=0 else 0) for (i,_),d in zip(intervals,(dp,dt,dr))]
        indices.append((ip*len(axes[1].values)+it)*len(axes[2].values)+ir)
    return indices,weights


def _validate(table,axes):
    if len(table)!=math.prod(len(axis.values) for axis in axes):raise ValueError('Runtime table grid mismatch')
    if any(len(row)!=52 for row in table):raise ValueError('Expected 52 prepared float32 values per condition')


def interpolate_runtime52(table,axes,query):
    """0x140098170: float32 weights, products and additions, no fused operation."""
    _validate(table,axes)
    indices,weights=corners(axes,query)
    weights=[f32(w) for w in weights]
    out=[f32(weights[0]*f32(v)) for v in table[indices[0]]]
    for index,weight in zip(indices[1:],weights[1:]):
        out=[f32(old+f32(weight*f32(v))) for old,v in zip(out,table[index])]
    return out


def interpolate_coefficients(table,axes,query):
    """0x140098490: four float32 fields at byte0x20, double arithmetic."""
    _validate(table,axes)
    indices,weights=corners(axes,query)
    out=[f32(v)*weights[0] for v in table[indices[0]][8:12]]
    for index,weight in zip(indices[1:],weights[1:]):
        out=[old+f32(v)*weight for old,v in zip(out,table[index][8:12])]
    return out


def evaluate_cubic(coefficients,x):
    """0x140094930 Horner evaluation; volume coefficients use total contact load N.

    ModMode99f260/9a4d50 establishes the volume-generation path; see qsa_volume.
    This arithmetic helper remains generic and does not clamp its argument.
    """
    if len(coefficients)!=4:raise ValueError('Four coefficients required')
    a,b,c,d=coefficients
    return ((d*x+c)*x+b)*x+a
