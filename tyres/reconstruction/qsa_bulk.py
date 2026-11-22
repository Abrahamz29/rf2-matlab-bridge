"""Native ModMode tetrahedral bulk primitives (998380/998880/998e90).

Explicit records/rotations, no generic finite-element replacement.
"""
from dataclasses import dataclass, replace
import math

TETRAHEDRA=((0,1,4,2),(1,2,3,7),(1,2,7,4),(1,4,7,5),(2,4,6,7),
            (3,5,6,7),(0,5,4,6),(0,3,5,6),(0,3,6,2),(1,0,3,5))


def _vectors(values,n):
    v=tuple(tuple(map(float,row)) for row in values)
    if len(v)!=n or any(len(row)!=3 or not all(map(math.isfinite,row)) for row in v):
        raise ValueError(f'Expected {n} finite 3-vectors')
    return v


@dataclass(frozen=True)
class TetraForceResult:
    displacements: tuple
    local_forces: tuple
    forces: tuple


@dataclass(frozen=True)
class TetraRecord:
    rotation: tuple
    gradients: tuple
    lambda_scaled: float
    mu_scaled: float
    geometry_map: tuple


def geometry_map(centered_scaled):
    """99a5f0 four-by-seven Gauss-Jordan; return None on exact singular pivot."""
    p=_vectors(centered_scaled,4)
    a=[[p[j][c] for j in range(4)]+[float(c==j) for j in range(3)] for c in range(3)]
    a.append([1.,1.,1.,1.,0.,0.,0.])
    for k in range(4):
        best=k; magnitude=abs(a[k][k])
        for j in range(k+1,4):
            if magnitude<abs(a[j][k]): best=j; magnitude=abs(a[j][k])
        if best!=k:
            for c in range(k,7): a[k][c],a[best][c]=a[best][c],a[k][c]
        if a[k][k]==0.: return None
        reciprocal=1./a[k][k]
        for c in range(k+1,7): a[k][c]=a[k][c]*reciprocal
        for j in (*range(k),*range(k+1,4)):
            factor=a[j][k]
            for c in range(k+1,7): a[j][c]=a[j][c]-a[k][c]*factor
    return tuple(tuple(row[4:7]) for row in a)


def _inverse_transpose(a):
    b=[a[8]*a[4]-a[7]*a[5],a[6]*a[5]-a[3]*a[8],a[3]*a[7]-a[6]*a[4],
       a[2]*a[7]-a[1]*a[8],a[0]*a[8]-a[6]*a[2],a[6]*a[1]-a[0]*a[7],
       a[5]*a[1]-a[4]*a[2],a[3]*a[2]-a[0]*a[5],a[0]*a[4]-a[3]*a[1]]
    divisor=b[0]*a[0]+b[1]*a[1]+b[2]*a[2]
    if not math.isfinite(divisor) or divisor==0.: raise ValueError('Singular or nonfinite native polar determinant')
    reciprocal=1./divisor
    return [x*reciprocal for x in b]


def polar_rotation(matrix, *, max_iterations=100):
    """0b5ed0 scaled Newton iteration; iteration cap is an offline guard."""
    a=list(map(float,matrix))
    if len(a)!=9 or not all(map(math.isfinite,a)): raise ValueError('Finite matrix9 required')
    norm=a[8]*a[8]
    for x in a[:8]: norm=norm+x*x
    for iteration in range(max_iterations):
        if not math.isfinite(norm) or norm<=0.:
            raise ValueError('Nonfinite or zero native polar norm')
        inverse=_inverse_transpose(a)
        invnorm=inverse[0]*inverse[0]
        for x in inverse[1:]: invnorm=invnorm+x*x
        ratio=invnorm/norm
        if not math.isfinite(ratio) or ratio<=0.:
            raise ValueError('Nonfinite or zero native polar scaling ratio')
        factor=math.sqrt(math.sqrt(ratio))
        inverse_factor=.5/factor; direct_factor=factor*.5
        a[0]=direct_factor*a[0]+inverse_factor*inverse[0]
        for j in range(1,9): a[j]=inverse_factor*inverse[j]+direct_factor*a[j]
        norm=a[0]*a[0]
        for x in a[1:]: norm=norm+x*x
        if not math.isfinite(norm):
            raise ValueError('Nonfinite native polar iterate')
        if not 1.430511474609375e-6<abs(norm-3.): return tuple(a)
    raise RuntimeError('Native polar iteration exceeded offline safety cap')


def update_rotation(positions, mapping):
    """9993b0 positive determinant path; explicit failure for native RSQRTSS fallback."""
    p=_vectors(positions,4); g=_vectors(mapping,4)
    a=[]
    for c in range(3):
        order=(0,1,2,3) if c==0 else (1,0,2,3)
        for col in range(3):
            value=p[order[0]][c]*g[order[0]][col]
            for node in order[1:]: value=value+p[node][c]*g[node][col]
            a.append(value)
    determinant=(a[3]*a[2]-a[0]*a[5])*a[7]+(a[5]*a[1]-a[4]*a[2])*a[6]+(a[0]*a[4]-a[3]*a[1])*a[8]
    if not math.isfinite(determinant): raise ValueError('Nonfinite deformation determinant')
    if determinant<=0.:
        raise NotImplementedError('Native inverted-tetra fallback999720 requires hardware RSQRTSS semantics')
    return polar_rotation(a)


def initialize_tetra(positions, young_modulus, poisson_ratio, thermal_scale=1.0):
    """999fd0 record initialization; caller998710 supplies half the hex E."""
    p=_vectors(positions,4)
    if not all(map(math.isfinite,(young_modulus,poisson_ratio,thermal_scale))):
        raise ValueError('Finite material and thermal parameters required')
    # ASM99a18d..228 adds p1+p0, then p2, then p3. Decompiled unparenthesized
    # reverse-vertex expression loses the grouping and changes face gradients.
    center=tuple((p[3][c]+(p[2][c]+(p[1][c]+p[0][c])))*.25 for c in range(3))
    q=tuple(tuple((point[c]-center[c])*thermal_scale for c in range(3)) for point in p)
    mapping=geometry_map(q)
    if mapping is None: raise ValueError('Singular native geometry map; output would remain unchanged')
    rotation=update_rotation(p,mapping)
    gradients=[]
    for i in range(4):
        x,y,z=q[3-i]; ax,ay,az=q[(2+i)%4]; bx,by,bz=q[(5-i)%4]
        gradients.append(((((y*az-ay*z)+by*z)-bz*y)+bz*ay-by*az,
                          ((((ax*z-x*az)+bz*x)-bx*z)+bx*az)-ax*bz,
                          ((((x*ay-ax*y)+bx*y)-x*by)+ax*by)-bx*ay))
    e1=tuple(p[1][c]-p[0][c] for c in range(3))
    e2=tuple(p[2][c]-p[0][c] for c in range(3))
    e3=tuple(p[3][c]-p[0][c] for c in range(3))
    ax,ay,az=e1; bx,by,bz=e2; cx,cy,cz=e3
    denominator=(cy*(az*bx-bz*ax)+(ay*bz-az*by)*cx+cz*(by*ax-ay*bx))*6.0
    if denominator==0.: raise ValueError('Zero native tetra volume')
    factor=-1./denominator
    mu=(young_modulus/((poisson_ratio+1.)*2.))*factor
    lam=((young_modulus*poisson_ratio)/((1.-poisson_ratio*2.)*(poisson_ratio+1.)))*factor
    return TetraRecord(rotation,tuple(gradients),lam,mu,mapping)


def initialize_hex(positions, young_modulus, poisson_ratio, thermal_scale=1.0):
    """998710: preserve native ten-tet topology and E*0.5 per tetrahedron."""
    p=_vectors(positions,8)
    return tuple(initialize_tetra([p[i] for i in indices],young_modulus*.5,poisson_ratio,thermal_scale)
                 for indices in TETRAHEDRA)


def update_hex_rotations(positions, tetra_records):
    """998610 optional rotation refresh before998380 force accumulation."""
    p=_vectors(positions,8)
    if len(tetra_records)!=10: raise ValueError('Ten native tetra records required')
    return tuple(replace(record,rotation=update_rotation([p[i] for i in indices],record.geometry_map))
                 for indices,record in zip(TETRAHEDRA,tetra_records))


def hex_mass_contributions(positions, density, *, initial_masses=None, initial_volumes=None):
    """998100 accumulates signed triple-product/48 per tetra node, then density.

    Returns (masses, volumes); orientation is deliberately not absolutized.
    """
    p=_vectors(positions,8)
    if not math.isfinite(density): raise ValueError('Finite density required')
    masses=list(map(float,initial_masses)) if initial_masses is not None else [0.]*8
    volumes=list(map(float,initial_volumes)) if initial_volumes is not None else [0.]*8
    if len(masses)!=8 or len(volumes)!=8 or not all(map(math.isfinite,masses+volumes)):
        raise ValueError('Eight finite initial masses and volumes required')
    for indices in TETRAHEDRA:
        a,b,c,d=(p[i] for i in indices)
        ax,ay,az=(b[k]-a[k] for k in range(3))
        bx,by,bz=(c[k]-a[k] for k in range(3))
        cx,cy,cz=(d[k]-a[k] for k in range(3))
        volume=(cy*(az*bx-bz*ax)+(ay*bz-az*by)*cx+cz*(ax*by-ay*bx))*0.020833333333333332
        mass=volume*density
        for node in indices:
            masses[node]=mass+masses[node]
            volumes[node]=volume+volumes[node]
    return tuple(masses),tuple(volumes)


def linear_tetra_forces(displacements, gradients, lambda_scaled, mu_scaled):
    """998e90: consume four vector displacements and four native face gradients.

    lambda_scaled/mu_scaled already contain the signed geometric factor from
    999fd0. No absolute volume, gradient normalization, or extra minus sign.
    """
    u=_vectors(displacements,4); g=_vectors(gradients,4)
    if not all(map(math.isfinite,(lambda_scaled,mu_scaled))): raise ValueError('Finite material coefficients required')
    def dot(a,b):
        value=u[0][a]*g[0][b]
        for node in range(1,4): value=value+g[node][b]*u[node][a]
        return value
    xx=dot(0,0); yy=dot(1,1); zz=dot(2,2)
    xy=dot(0,1); yx=dot(1,0); yz=dot(1,2); zy=dot(2,1); zx=dot(2,0); xz=dot(0,2)
    twice_mu=mu_scaled*2.0
    trace=(yy+xx+zz)*lambda_scaled
    szz=twice_mu*zz+trace; sxx=twice_mu*xx+trace; syy=twice_mu*yy+trace
    syz=mu_scaled*(zy+yz); sxy=mu_scaled*(yx+xy); sxz=mu_scaled*(xz+zx)
    return tuple((gy*sxy+gx*sxx+gz*sxz,
                  sxy*gx+syy*gy+syz*gz,
                  syz*gy+szz*gz+sxz*gx) for gx,gy,gz in g)


def tetra_force_step(positions, reference_centered_scaled, rotation, gradients,
                     lambda_scaled, mu_scaled, initial_forces=None):
    """998880: centroid removal, R-transpose displacement, force, R rotation.

    rotation is row-major nine doubles. Caller controls rotation refresh.
    """
    p=_vectors(positions,4); ref=_vectors(reference_centered_scaled,4)
    r=tuple(map(float,rotation))
    if len(r)!=9 or not all(map(math.isfinite,r)): raise ValueError('Finite row-major rotation required')
    old=_vectors(initial_forces,4) if initial_forces is not None else ((0.0,0.0,0.0),)*4
    center=tuple(((p[0][c]+p[1][c])+p[2][c]+p[3][c])*.25 for c in range(3))
    displacement=[]
    for i,point in enumerate(p):
        x,y,z=(point[c]-center[c] for c in range(3))
        displacement.append(tuple((r[c]*x+r[3+c]*y+r[6+c]*z)-ref[i][c] for c in range(3)))
    local=linear_tetra_forces(displacement,gradients,lambda_scaled,mu_scaled)
    out=[]
    for i,(x,y,z) in enumerate(local):
        if i<2:
            fx=y*r[1]+x*r[0]+z*r[2]+old[i][0]
            fz=y*r[7]+x*r[6]+z*r[8]+old[i][2]
        else:
            fx=x*r[0]+y*r[1]+z*r[2]+old[i][0]
            fz=x*r[6]+y*r[7]+z*r[8]+old[i][2]
        fy=x*r[3]+y*r[4]+z*r[5]+old[i][1]
        out.append((fx,fy,fz))
    return TetraForceResult(tuple(displacement),local,tuple(out))


def hex_force_step(positions, reference_positions, thermal_scale, tetra_records, initial_forces=None):
    """998380: ten tetrahedra in the binary topology table's fixed order.

    Each record supplies rotation, gradients, lambda_scaled and mu_scaled.
    Reference centroid order is vertex1, vertex0, vertex2, vertex3 as native.
    """
    p=_vectors(positions,8); ref=_vectors(reference_positions,8)
    if len(tetra_records)!=10: raise ValueError('Ten native tetra records required')
    if not math.isfinite(thermal_scale): raise ValueError('Finite thermal scale required')
    out=list(_vectors(initial_forces,8) if initial_forces is not None else ((0.,0.,0.),)*8)
    for indices,record in zip(TETRAHEDRA,tetra_records):
        q=[ref[i] for i in indices]
        center=tuple((q[1][c]+q[0][c]+q[2][c]+q[3][c])*.25 for c in range(3))
        centered=tuple(tuple((point[c]-center[c])*thermal_scale for c in range(3)) for point in q)
        result=tetra_force_step([p[i] for i in indices],centered,record.rotation,record.gradients,
                               record.lambda_scaled,record.mu_scaled,[out[i] for i in indices])
        for i,force in zip(indices,result.forces): out[i]=force
    return tuple(out)
