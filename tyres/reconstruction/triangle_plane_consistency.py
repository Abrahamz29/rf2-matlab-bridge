"""Geometric consistency check, not a reconstruction of native aab010."""
import math


def triangle_plane(vertices):
    """Return a unit plane using explicit reverse-winding cross(c-a, b-a).

The implementation below uses cross(c-a,b-a). Native winding policy is not
established by one observed triangle; callers must not treat this as its law.
"""
    if len(vertices)!=3 or any(len(v)!=3 for v in vertices) or not all(math.isfinite(x) for v in vertices for x in v):
        raise ValueError('Three finite vertices required')
    a,b,c=vertices;u=tuple(c[i]-a[i] for i in range(3));v=tuple(b[i]-a[i] for i in range(3))
    n=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
    length=math.sqrt(sum(x*x for x in n))
    if not math.isfinite(length) or length==0:raise ValueError('Nondegenerate finite triangle required')
    normal=tuple(x/length for x in n);constant=sum(x*y for x,y in zip(normal,a))
    return normal,constant


def candidate_plane_checks(vertices,candidates):
    normal,constant=triangle_plane(vertices);rows=[]
    for c in candidates:
        point=tuple(c['point']);actual=tuple(c['normal']);depth=c['depth']
        if len(point)!=3 or len(actual)!=3 or not all(map(math.isfinite,(*point,*actual,depth))):raise ValueError('Finite candidate geometry required')
        residual=sum(x*y for x,y in zip(normal,point))-constant
        # Normals are compared both signs: only the plane is determined here.
        error=min(max(abs(x-y) for x,y in zip(normal,actual)),max(abs(x+y) for x,y in zip(normal,actual)))
        rows.append(dict(pool_index=c['pool_index'],plane_residual=residual,unoriented_normal_error=error,
                         exact_reverse_winding_normal=normal==actual,depth_is_positive=depth>0))
    return dict(geometric_normal=normal,plane_constant=constant,rows=rows,
                limitation='Plane consistency only: no segment endpoints or native helper internals supplied')
