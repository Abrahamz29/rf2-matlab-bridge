"""Stored lookup to 52-float runtime table, Dedicated 0x140501be0.

Seven-node descriptors follow arc-length centers from 0x1404f2cb0. Angle-boundary identification uses native helpers0x1404f43b0/0x1404f4150
and the explicit RealtimeCamberLimit input.
"""
from dataclasses import dataclass
import math
try:
    from .lookup_runtime import f32
except ImportError:
    from lookup_runtime import f32


@dataclass(frozen=True)
class NodeSample:
    index: int
    fraction: float


def angle_crossing(a,b,target):
    """0x1404f4150 signed wrapped crossing fraction, or -1 when absent."""
    a=a-target;b=b-target
    while a < -math.pi:a=a+2*math.pi
    while a >= math.pi:a=a-2*math.pi
    while b < -math.pi:b=b+2*math.pi
    while b >= math.pi:b=b-2*math.pi
    if a*b<=0:
        return .5 if a==0 and b==0 else a/(a-b)
    return -1.0


def normal_angles(geometry):
    """0x1404f43b0 incoming angle plus half-angle plus pi/2."""
    points=tuple(tuple(float(v) for v in xy) for xy in geometry)
    if len(points)<2:raise ValueError('At least two geometry nodes required')
    result=[]
    for i,(x,y) in enumerate(points):
        incoming=math.atan2(y-points[i-1][1],x-points[i-1][0]) if i else None
        outgoing=math.atan2(y-points[i+1][1],x-points[i+1][0]) if i<len(points)-1 else incoming+math.pi
        if incoming is None:incoming=outgoing-math.pi
        half=(outgoing-incoming)*.5
        if half<=0:half=half+math.pi
        result.append(incoming+half+math.pi*.5)
    return result


def find_tread_crossings(geometry,camber_limit_radians):
    """0x1404f2cb0 selects crossings nearest N/3 and 2*N/3."""
    if not math.isfinite(camber_limit_radians):raise ValueError('Nonfinite camber limit')
    angles=normal_angles(geometry);n=len(angles)
    left=-1e9;right=-1e9
    for i,(a,b) in enumerate(zip(angles,angles[1:])):
        t=angle_crossing(a,b,camber_limit_radians)
        if t>=0 and abs(t+i-n/3.0)<abs(left-n/3.0):left=t+i
        t=angle_crossing(a,b,-camber_limit_radians)
        if t>=0 and abs(t+i-(n*2.0)/3.0)<abs(right-(n*2.0)/3.0):right=t+i
    if left==-1e9 or right==-1e9:
        raise ValueError('No tread crossing; native sentinel fallback is not a valid offline tread')
    return min(max(left,1e-9),n-1-1e-9),min(max(right,1e-9),n-1-1e-9)


def samples_from_geometry(geometry,camber_limit_radians):
    return select_seven_nodes(geometry,*find_tread_crossings(geometry,camber_limit_radians))


def select_seven_nodes(geometry,left_crossing,right_crossing):
    """Seven equal arc-length cell centers between fractional node boundaries.

    Coordinates correspond to native node offsets0 and8 (not e8/f0).
    Crossings are outputs of find_tread_crossings or independently established
    fractional boundaries; arbitrary tread-edge defaults are not supplied.
    """
    points=tuple(tuple(float(v) for v in xy) for xy in geometry)
    if len(points)<2 or any(len(xy)!=2 or not all(math.isfinite(v) for v in xy) for xy in points):
        raise ValueError('Finite two-dimensional geometry with at least two nodes required')
    if not all(math.isfinite(v) for v in [left_crossing,right_crossing]):raise ValueError('Nonfinite boundary')
    last=len(points)-1
    left=min(max(left_crossing,1e-9),last-1e-9)
    right=min(max(right_crossing,1e-9),last-1e-9)
    if right<=left:raise ValueError('Tread crossings must be ordered')
    lengths=[math.sqrt((b[0]-a[0])**2+(b[1]-a[1])**2) for a,b in zip(points,points[1:])]
    if any(length<=0 for length in lengths):raise ValueError('Zero-length geometry segment')
    il=int(left);ir=int(right)
    left_partial=(left-il)*lengths[il]
    right_partial=(right-ir)*lengths[ir]
    width=right_partial-left_partial
    for length in lengths[il:ir]:width=width+length
    interval=width*(1.0/7.0)
    # Native traverses from node0 through left sidewall, then seven tread cells,
    # recording each cell's halfway point after the first of two half traversals.
    left_length=left_partial
    for length in lengths[:il]:left_length=left_length+length
    index=0;fraction=0.0
    def advance(distance):
        nonlocal index,fraction
        while True:
            remaining=(1.0-fraction)*lengths[index]
            taken=min(distance,remaining)
            step=(taken/remaining)*(1.0-fraction) if remaining>0 else 0.0
            if distance<=remaining:
                fraction=fraction+step
                return NodeSample(index,fraction)
            distance=distance-remaining
            index+=1;fraction=0.0
            if index>=len(lengths):raise ValueError('Arc traversal exceeded geometry')
    advance(left_length*.5);advance(left_length*.5)
    samples=[]
    for _ in range(7):
        samples.append(advance(interval*.5));advance(interval*.5)
    return tuple(samples)


def transform_record(header,node_values,samples,*,coordinate_scales=(1.0,1.0),
                     inertia_multipliers=(1.0,1.0,1.0),inertia_override=None,
                     source_inertia=None,source_header012=None):
    """Known record conversion plus optional native inertia postprocessing.

    coordinate_scales map native root offsets d60/d68 (names unresolved).
    Override requires positive triple and original inertia/header012 metadata;
    callers cannot silently substitute zero or a tyre-specific guessed scale.
    """
    if len(header)!=24 or len(samples)!=7:raise ValueError('Expected24 header values and7 samples')
    if any(len(row)!=4 for row in node_values):raise ValueError('Expected4 doubles per source node')
    if len(coordinate_scales)!=2 or len(inertia_multipliers)!=3:raise ValueError('Invalid scale shape')
    values=list(header)+[v for row in node_values for v in row]+list(coordinate_scales)+list(inertia_multipliers)
    if not all(math.isfinite(v) for v in values):raise ValueError('Nonfinite record or scale')
    result=[f32(v) for v in header]
    for sample in samples:
        i=sample.index;t=sample.fraction
        if not isinstance(i,int) or not 0<=i<len(node_values)-1 or not 0<=t<=1:raise ValueError('Invalid node sample')
        a=node_values[i];b=node_values[i+1]
        mixed=[(bv-av)*t+av for av,bv in zip(a,b)]
        x=f32(mixed[0]*coordinate_scales[0]);y=f32(mixed[1]*coordinate_scales[1])
        norm=math.sqrt(mixed[3]*mixed[3]+mixed[2]*mixed[2])
        normal=(f32((1.0/norm)*mixed[2]),f32((1.0/norm)*mixed[3])) if norm>0 else (0.0,-1.0)
        result.extend([x,y,*normal])
    if inertia_override is not None:
        if len(inertia_override)!=3 or not all(math.isfinite(v) and v>0 for v in inertia_override):raise ValueError('Positive inertia override triple required')
        if source_inertia is None or source_header012 is None or len(source_inertia)!=3 or len(source_header012)!=3:raise ValueError('Original metadata required for inertia override')
        if not all(math.isfinite(v) and v>0 for v in source_inertia) or not all(math.isfinite(v) for v in source_header012):raise ValueError('Invalid source metadata')
        for k in range(3):
            result[k]=f32((inertia_override[k]/source_inertia[k])*source_header012[k])
            result[5+k]=f32(inertia_override[k])
    for k,scale in enumerate(inertia_multipliers):
        if scale!=1:
            result[k]=f32(f32(scale)*result[k]);result[5+k]=f32(f32(scale)*result[5+k])
    return result


def build_runtime_table(records,samples,**options):
    return [transform_record(row['header_f64'],row['node_f64x4'],samples,**options) for row in records]
