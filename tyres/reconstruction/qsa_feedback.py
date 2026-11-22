"""Load preparation from ModMode991540 and its four weighted-mean helpers.

This is preparation for initial_forces, not an equilibrium solver.
"""
from dataclasses import dataclass
import math
import struct
from .qsa_initial_forces import _inputs


@dataclass(frozen=True)
class FeedbackResult:
    patch_force: tuple
    width_parameter: float
    mean_position: tuple
    mean_velocity: tuple
    automatic_width: bool
    central_radius: float | None
    angle_argument: float | None


def _divide(a,b):
    # Preserve ordinary IEEE division outcomes for zero native denominators.
    if b == 0.0:
        if a == 0.0 or math.isnan(a): return math.nan
        return math.copysign(math.inf, a*math.copysign(1.0,b))
    return a/b


def native_acos_unit_interval(value):
    """55d75c arithmetic on [0,1], the only domain passed by991540.

    The native coefficient sequence and high-word truncation are retained;
    floating exception flags and out-of-domain CRT callbacks are not modeled.
    """
    if not math.isfinite(value) or not 0.0<=value<=1.0:
        raise ValueError('Expected finite acos argument in [0,1]')
    if value < 2.0**-56: return 1.5707963267948966
    if value == 1.0: return 0.0
    if value < 0.5:
        square=value*value; root=value
    else:
        square=(1.0-value)*0.5; root=math.sqrt(square)
    numerator=((((((square*4.82901920344787e-05+0.0010924269723507467)*square-
                   0.054998980923568586)*square+0.27555817525693765)*square-
                 0.4450172168676356)*square+0.22748583555693502)*square)
    denominator=((((square*0.10586942208720437-0.9436391370324927)*square+
                   2.76568859157271)*square-3.2843150572095867)*square+1.3649150133416104)
    ratio=numerator/denominator
    if value < 0.5:
        return 1.5707963267948966-(value-(6.123233995736766e-17-ratio*value))
    high=struct.unpack('<d',struct.pack('<Q',struct.unpack('<Q',struct.pack('<d',root))[0]&0xffffffff00000000))[0]
    return ((square-high*high)/(high+root))*2.0+root*2.0*ratio+high*2.0


def feedback_prepare(positions, velocities, masses, geometry_y, *, layers, sections,
                     target_x=0.0, target_z=0.0, patch_force=(0.0,0.0),
                     width_parameter=0.0, plane_offset=0.0, angle_function=native_acos_unit_interval, _validated=False):
    """Apply X then Z feedback, then recompute automatic width if required.

    Native offsets: targets98/a0, forcesb8/c0, widthb0, planeoffset88.
    angle_function defaults to the reconstructed native55d75c acos branch.
    Zero target leaves that force unchanged, rather than targeting zero.
    Width<=0 is recomputed whenever an updated patch force is nonzero.
    """
    if _validated:
        p,m,g,v=positions,masses,geometry_y,velocities
    else:
        p,m,g = _inputs(positions,masses,geometry_y,layers,sections)
        v,_,_ = _inputs(velocities,masses,geometry_y,layers,sections)
    if len(patch_force)!=2 or not all(map(math.isfinite,(*patch_force,target_x,target_z,width_parameter,plane_offset))):
        raise ValueError('Finite scalar feedback settings required')
    low=0.0
    for value in g:
        if value<=low: low=value
    cutoff=low*0.95
    def mean(values,component):
        numerator=0.0; denominator=0.0
        for node,value in enumerate(g):
            if value<cutoff:
                index=(layers-1)*len(g)+node
                denominator=denominator+m[index]
                numerator=numerator+m[index]*values[index][component]
        return _divide(numerator,denominator)
    loads=list(map(float,patch_force)); means_p=[None,None]; means_v=[None,None]
    for axis,(component,target) in enumerate(((0,target_x),(2,target_z))):
        if target!=0.0:
            means_p[axis]=mean(p,component)
            spring=(target-means_p[axis])*10000000.0
            means_v[axis]=mean(v,component)
            loads[axis]=spring-means_v[axis]*2500.0
    automatic=(loads[0]!=0.0 or loads[1]!=0.0) and width_parameter<=0.0
    radius=None; argument=None
    if automatic:
        radius_squared=0.0
        for index in range(len(g)*3//7,len(g)*4//7+1):
            square=g[index]*g[index]
            if radius_squared<=square: radius_squared=square
        radius=math.sqrt(radius_squared)
        raw=1.0-_divide((-radius-plane_offset)*0.41,-radius)
        lower=0.0
        if 0.0<=raw: lower=raw
        argument=1.0
        if lower<=1.0: argument=lower
        angle=angle_function(argument)
        width=((angle*2.0)*float(sections))*0.15915494309189535
        lower=2.0
        if 2.0<=width: lower=width
        upper=float(sections)*0.25
        if lower<=upper: upper=lower
        width_parameter=-upper
    return FeedbackResult(tuple(loads),width_parameter,tuple(means_p),tuple(means_v),
                          automatic,radius,argument)
