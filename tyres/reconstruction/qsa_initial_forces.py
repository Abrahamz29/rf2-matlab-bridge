"""ModMode initial forces: 987ac0, selection 991460, normalizers 0b9ea0.

Reference geometry explicitly retains the native different angular indices.
No link, pressure, plane or optional feedback force is computed here.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class Selection:
    radial_cutoff: float
    edge: int
    edge_fraction: float


def selection_descriptor(geometry_y, width_parameter):
    values = tuple(map(float, geometry_y))
    if not all(math.isfinite(v) for v in values + (width_parameter,)):
        raise ValueError('Finite geometry and width required')
    low = 0.0
    for value in values:
        if value <= low: low = value
    half = abs(width_parameter) * 0.5
    # Native conversion truncates toward zero, then stores an unsigned int.
    edge = (100 - int(100.5 - half)) & 0xffffffff
    return Selection(low * 0.95, edge, (half + 0.5) - float(edge))


def _patch_weight(section, sections, selection):
    other_edge = (sections - selection.edge) & 0xffffffff
    if section <= selection.edge or other_edge <= section:
        if section == selection.edge or section == other_edge:
            return selection.edge_fraction
        return 1.0
    return None


def _inputs(positions, masses, geometry_y, layers, sections):
    p = tuple(tuple(map(float, v)) for v in positions)
    m = tuple(map(float, masses)); g = tuple(map(float, geometry_y))
    if not isinstance(layers,int) or layers < 1 or not isinstance(sections,int) or sections < 1:
        raise ValueError('Positive layer and section counts required')
    if not g or len(p) != layers*sections*len(g) or len(m) != len(p):
        raise ValueError('Expected section/layer/profile flattened states')
    if any(len(v)!=3 or not all(math.isfinite(x) for x in v) for v in p):
        raise ValueError('Finite 3-vector positions required')
    if any(not math.isfinite(v) or v<0 for v in m) or not all(map(math.isfinite,g)):
        raise ValueError('Finite geometry and nonnegative masses required')
    return p,m,g


def _reference_x(geometry_x, nodes):
    if geometry_x is None: return None
    x=tuple(map(float,geometry_x))
    if len(x)!=nodes or not all(map(math.isfinite,x)):
        raise ValueError('Reference geometry needs one finite X per profile node')
    return x


def distribution_reciprocals(positions, masses, geometry_y, *, layers, sections, selection,
                             reference_geometry_x=None):
    """Return native eight entries: patch Ixyz/mass, selected Ixyz/mass.

    Empty/zero inertia sums yield positive infinity as native DIVSD does.
    Only the outer layer and geometry_y < cutoff contribute; order is sector
    ascending, then profile ascending.
    """
    p,m,g = _inputs(positions,masses,geometry_y,layers,sections)
    ref=_reference_x(reference_geometry_x,len(g))
    sums = [0.0]*8
    for section in range(sections):
        weight = _patch_weight(section,sections,selection)
        for node,y0 in enumerate(g):
            if not y0 < selection.radial_cutoff: continue
            i = ((section*layers + layers-1)*len(g)) + node
            x,y,z = p[i]; mass=m[i]
            if ref is not None:
                angle=(float(section)*6.283185307179586)*(1.0/float(sections))
                x,y,z=ref[node],g[node]*math.cos(angle),g[node]*math.sin(angle)
            ix=(y*y+z*z)*mass; iy=(x*x+z*z)*mass; iz=(x*x+y*y)*mass
            values=(ix,iy,iz,mass)
            for c,value in enumerate(values):
                if weight is not None:
                    term = weight*mass if c==3 else value*weight
                    sums[c] = sums[c] + term
                sums[c+4] = sums[c+4] + value
    return tuple(1.0/v if v != 0.0 else math.inf for v in sums)


def initial_forces(positions, masses, geometry_y, *, layers, sections, selection,
                   reciprocals, angular_speed=0.0, rotational_blend=0.0,
                   patch_force=(0.0,0.0), selected_force=(0.0,0.0,0.0),
                   selected_torque=(0.0,0.0,0.0), reference_geometry_x=None):
    """Overwrite native force vectors, with default current-coordinate torque path.

    patch_force contains native state+b8 and state+c0 (x and z); selected_force
    contains c8,d0,d8; selected_torque contains e0,e8,f0. Eight reciprocals must
    come from the same state/selection; optional feedback991540 is separate.
    """
    p,m,g = _inputs(positions,masses,geometry_y,layers,sections)
    ref=_reference_x(reference_geometry_x,len(g))
    r=tuple(map(float,reciprocals))
    if len(r)!=8 or len(patch_force)!=2 or len(selected_force)!=3 or len(selected_torque)!=3:
        raise ValueError('Expected 8 reciprocals, 2 patch forces, and 3 force/torque entries')
    inputs=(angular_speed,rotational_blend,*patch_force,*selected_force,*selected_torque)
    if not all(map(math.isfinite,inputs)): raise ValueError('Finite load settings required')
    out=[]; nodes=len(g)
    angular_discrete=(angular_speed*float(sections))*0.15915494309189535
    for i,(x,y,z) in enumerate(p):
        section=i//(layers*nodes); layer=(i//nodes)%layers; node=i%nodes
        indices=[(((section+d)%sections)*layers+layer)*nodes+node for d in (2,1,-1,-2)]
        mass=m[i]; centrifugal=(angular_speed*angular_speed)*mass
        discrete=-(angular_discrete*angular_discrete)*mass
        stencil=[]
        for c in range(3):
            a,b,d,e=(p[j][c] for j in indices)
            stencil.append(a*0.16666666666666666+b*0.3333333333333333+
                           ((d*0.3333333333333333+e*0.16666666666666666)-p[i][c]))
        fy=centrifugal*y; fz=centrifugal*z
        fx=(discrete*stencil[0])*rotational_blend
        fy=(stencil[1]*discrete-fy)*rotational_blend+fy
        fz=(stencil[2]*discrete-fz)*rotational_blend+fz
        if layer==layers-1 and g[node]<selection.radial_cutoff:
            weight=_patch_weight(section,sections,selection)
            if weight is not None:
                scale=(weight*mass)*r[3]
                fz=fz+scale*patch_force[1]; fy=fy+scale*0.0; fx=scale*patch_force[0]+fx
            scale=mass*r[7]
            fx=fx+selected_force[0]*scale
            fy=fy+selected_force[1]*scale
            fz=fz+selected_force[2]*scale
            if ref is not None:
                # Assembly confirms global state index, NOT section index.
                angle=(float(i)*6.283185307179586)/float(sections)
                x,y,z=ref[node],g[node]*math.cos(angle),g[node]*math.sin(angle)
            xx=x*x
            if (y*y+z*z)*mass>0.0:
                scale=(selected_torque[0]*r[4])*mass
                fx=fx+scale*0.0; fy=fy+scale*-z; fz=fz+scale*y
            if (xx+z*z)*mass>0.0:
                scale=(selected_torque[1]*r[5])*mass
                fx=fx+scale*z; fy=fy+scale*0.0; fz=fz+scale*-x
            if (xx+y*y)*mass>0.0:
                scale=(selected_torque[2]*r[6])*mass
                fz=fz+scale*0.0; fx=fx+scale*-y; fy=fy+scale*x
        out.append((fx,fy,fz))
    return tuple(out)
