"""Native inner-profile construction, ModMode996870 and angle helper996a60.

Python libm replaces the target's sin/cos/atan2 implementations; bit equality
of transcendental results is not asserted. Source coordinate signs are retained.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class GeometryNode:
    outer: tuple
    inner: tuple
    thickness: float
    incoming_angle: float
    outgoing_angle: float
    half_angle: float
    offset_distance: float | None
    override: bool


def construct_inner_geometry(geometry, overrides=None):
    points=tuple(tuple(float(x) for x in p) for p in geometry)
    if len(points)<2 or any(len(p)!=3 or not all(math.isfinite(x) for x in p) for p in points):
        raise ValueError('At least two finite (coordinate0,coordinate1,thickness) triples required')
    if any(p[2]<0 for p in points):raise ValueError('Nonnegative thickness required offline')
    overrides=(None,)*len(points) if overrides is None else tuple(overrides)
    if len(overrides)!=len(points):raise ValueError('Override count mismatch')
    result=[]
    for i,(x,y,thickness) in enumerate(points):
        incoming=math.atan2(y-points[i-1][1],x-points[i-1][0]) if i else None
        outgoing=math.atan2(y-points[i+1][1],x-points[i+1][0]) if i<len(points)-1 else incoming+math.pi
        if incoming is None:incoming=outgoing-math.pi
        half=(outgoing-incoming)*0.5
        if half<=0:half=half+math.pi
        if overrides[i] is not None:
            inner=tuple(float(v) for v in overrides[i])
            if len(inner)!=2 or not all(math.isfinite(v) for v in inner):raise ValueError('Finite inner override pair required')
            distance=None
        else:
            divisor=math.sin(half)
            if divisor==0:raise ValueError('Degenerate profile corner: zero native thickness divisor')
            distance=thickness/divisor
            angle=incoming+half
            inner=(x-distance*math.cos(angle),y-distance*math.sin(angle))
        result.append(GeometryNode((x,y),inner,thickness,incoming,outgoing,half,distance,overrides[i] is not None))
    return tuple(result)


def geometry_from_tgm(model):
    """Use strict admitted TGM fields, retaining explicit InnerGeometryOverride."""
    model.require_valid()
    overrides=[]
    for node in model.nodes:
        values=[field.values for field in node.fields if field.key=='InnerGeometryOverride']
        if len(values)>1:raise ValueError('Duplicate InnerGeometryOverride')
        overrides.append(values[0] if values else None)
    return construct_inner_geometry([node.geometry for node in model.nodes],overrides)
