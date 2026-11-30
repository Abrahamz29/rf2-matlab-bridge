"""First 98f150 grid-cell candidate geometry, ASM 990c06..990f09.

Terrain query/triangulation remain external. The prepared primitive metric is
available separately in runtime_terrain_distance.py.
Finite prepared geometry only; degenerate coplanar division is rejected.
"""
from dataclasses import dataclass
import math
import sys


@dataclass(frozen=True)
class GridCandidate:
    point: tuple
    normal: tuple
    depth: float
    plane_constant: float
    segment_fraction: float


def select_primitive(first,second,third,point,distance):
    """990f12..990ff3 lazy primitive selector; 0 denotes native null.

distance(identity,point) may use runtime_terrain_distance.distance_provider.
Retains the first encountered primitive on equal distances. Call ordering is
intentional, including reevaluation when a prior result equals DBL_MAX.
"""
    if any(type(p) is not int or p<0 for p in (first,second,third)):
        raise ValueError('Nonnegative primitive identities required')
    if len(point)!=3 or not all(map(math.isfinite,point)):raise ValueError('Finite point3 required')
    def measure(p):
        value=distance(p,point)
        if not math.isfinite(value):raise ValueError('Finite supplied primitive metric required')
        return value
    selected=first;best=sys.float_info.max
    if second!=first and second!=0:
        if first!=0:best=measure(first)
        score=measure(second)
        if score<best:best=score;selected=second
    if third!=first and third!=second and third!=0:
        if best==sys.float_info.max and selected!=0:best=measure(selected)
        if measure(third)<best:selected=third
    return selected


def grid_candidate(start,end,*,origin,edge_a,edge_b,normal_y,x_bounds,z_bounds,
                   diagonal_sum,diagonal_threshold,triangle_index):
    """Produce one candidate for the native first (height-grid) branch.

edge_a/b are already subtracted vertex vectors. Native computes only normal
X/Z here; normal_y is the previously prepared terrain-grid coefficient.
triangle_index is 0 or1. diagonal_sum chooses x+z instead of x-z.
No pool admission or primitive assignment occurs in this function.
"""
    if any(len(v)!=3 for v in (start,end,origin,edge_a,edge_b)) or len(x_bounds)!=2 or len(z_bounds)!=2:
        raise ValueError('Expected vectors3 and bounds2')
    if triangle_index not in (0,1) or type(diagonal_sum) is not bool:
        raise ValueError('Explicit native triangle/diagonal selectors required')
    if not all(map(math.isfinite,(*start,*end,*origin,*edge_a,*edge_b,normal_y,*x_bounds,*z_bounds,diagonal_threshold))):
        raise ValueError('Finite geometry required')
    if x_bounds[0]>x_bounds[1] or z_bounds[0]>z_bounds[1]:raise ValueError('Ordered bounds required')
    ax,ay,az=edge_a;bx,by,bz=edge_b
    nx=by*az-bz*ay;nz=bx*ay-by*ax;ny=normal_y
    plane=(nx*origin[0]+ny*origin[1])+nz*origin[2]
    end_dot=(ny*end[1]+nx*end[0])+nz*end[2]
    if end_dot>plane:return None
    start_dot=(nx*start[0]+start[1]*ny)+nz*start[2]
    if start_dot<plane:return None
    denominator=start_dot-end_dot
    if denominator==0:raise ValueError('Native degenerate coplanar division is outside finite candidate scope')
    t=(start_dot-plane)/denominator
    point=((end[0]-start[0])*t+start[0],start[1]+(end[1]-start[1])*t,
           start[2]+(end[2]-start[2])*t)
    x,y,z=point
    if not (x_bounds[0]<=x<=x_bounds[1] and z_bounds[0]<=z<=z_bounds[1]):return None
    diagonal=x+z if diagonal_sum else x-z
    require_ge=(triangle_index==1) if diagonal_sum else (triangle_index==0)
    if (diagonal<diagonal_threshold if require_ge else diagonal>diagonal_threshold):return None
    norm2=(ny*ny+nx*nx)+nz*nz
    if norm2!=0:
        inv=1./math.sqrt(norm2);nx=inv*nx;ny=ny*inv;nz=nz*inv
    depth=((y-end[1])*ny+(x-end[0])*nx)+(z-end[2])*nz
    stored_plane=(ny*y+x*nx)+nz*z
    return GridCandidate(point,(nx,ny,nz),depth,stored_plane,t)
