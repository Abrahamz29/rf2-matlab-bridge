"""Source-to-force coefficient preparation from ModMode9917e0.

Plane stencil uses sector-zero outer-layer actual positions; bulk thermal
scale uses source material density relative to298.15K, not fitted expansion.
"""
from dataclasses import dataclass
import math
from .qsa_material import native_material_table
from .qsa_initialization import bulk_cells
from .qsa_bulk import initialize_hex
from .qsa_force_assembly import PreparedBulkCell,group_bulk_cells
from .tgm_input import strict_numbers


@dataclass(frozen=True)
class PlaneCoefficient:
    stiffness: float
    updated: bool
    cross_norm_sum: float
    cross_norm_terms: tuple
    tread_depth: float
    young_modulus: float | None


@dataclass(frozen=True)
class BulkPair:
    reference_density: float
    current_density: float
    young_modulus: float
    poisson_ratio: float
    thermal_scale: float


@dataclass(frozen=True)
class LinkTransition:
    compression_fraction: float
    tension_fraction: float
    blend: float


def source_link_transition(model):
    """9a6550 reader: source order compression,tension; derived +140 blend.

    Require an explicit pair rather than infer constructor defaults when absent.
    The existing axial-force implementation admits bounds bracketing zero only.
    """
    model.require_valid()
    rows=[strict_numbers(a.raw_value,width=2) for s in model.sections if s.name=='QuasiStaticAnalysis'
          for a in s.assignments if a.key=='PlyCompressionTensionTransition']
    if len(rows)!=1 or len(rows[0])!=2:raise ValueError('One explicit compression/tension transition pair required')
    compression,tension=rows[0]
    if not all(map(math.isfinite,rows[0])) or compression>0 or tension<0:
        raise ValueError('Finite source transition fractions bracketing zero required')
    denominator=max(1e-99,tension-compression)
    blend=(-1./denominator)*compression
    return LinkTransition(compression,tension,blend)


def _vector(value):
    row=tuple(map(float,value))
    if len(row)!=3 or not all(map(math.isfinite,row)):raise ValueError('Finite position3 required')
    return row


def plane_coefficient(position,neighbors,tread_depth,young_modulus,*,prior=None):
    """9917e0: eight adjacent fan pairs then four cardinal skip pairs.

    Missing neighbours are None. depth<=0 leaves native storage unchanged:
    callers must provide its prior value; no implicit zero initialization.
    """
    center=_vector(position);neighbors=tuple(neighbors)
    if len(neighbors)!=8:raise ValueError('Eight native neighbor slots required')
    if not math.isfinite(tread_depth):raise ValueError('Finite tread depth required')
    delta=[]
    for point in neighbors:
        delta.append(None if point is None else tuple(b-a for a,b in zip(center,_vector(point))))
    terms=[];total=0.
    pairs=tuple((i,(i+1)%8) for i in range(8))+((0,2),(2,4),(4,6),(6,0))
    for first,second in pairs:
        u,v=delta[first],delta[second]
        if u is None or v is None:terms.append(None);continue
        ux,uy,uz=u;vx,vy,vz=v
        cz=vy*ux-vx*uy
        cx=uy*vz-vy*uz
        cy=vx*uz-ux*vz
        norm=math.sqrt(cy*cy+cx*cx+cz*cz)
        total=total+norm;terms.append(norm)
    if tread_depth<=0.:
        if prior is None or not math.isfinite(prior):raise ValueError('Nonpositive tread depth requires explicit finite prior coefficient')
        return PlaneCoefficient(float(prior),False,total,tuple(terms),tread_depth,None)
    if young_modulus is None or not math.isfinite(young_modulus):raise ValueError('Finite current tread Young modulus required')
    stiffness=((total*0.08333333333333333)*young_modulus)/tread_depth
    if not math.isfinite(stiffness):raise ValueError('Nonfinite prepared plane stiffness')
    return PlaneCoefficient(stiffness,True,total,tuple(terms),tread_depth,young_modulus)


def bulk_pair(reference_a,reference_b,current_a,current_b):
    """9917e0 pair means and thermal scale; current zero density retains1."""
    rows=tuple(tuple(map(float,row)) for row in (reference_a,reference_b,current_a,current_b))
    if any(len(row)!=6 or not all(map(math.isfinite,row)) for row in rows):raise ValueError('Four finite six-property material samples required')
    ra,rb,a,b=rows
    reference=(ra[0]+rb[0])*.5;current=(a[0]+b[0])*.5
    scale=1.
    if current!=0.:
        ratio=reference/current
        if ratio<0.:raise ValueError('Negative native fractional-power density ratio')
        scale=math.pow(ratio,0.3333333333333333)
    return BulkPair(reference,current,(a[1]+b[1])*.5,(a[2]+b[2])*.5,scale)


def _field(node,name):
    fields=[f.values for f in node.fields if f.key==name]
    if len(fields)!=1:raise ValueError('Exactly one explicit '+name+' field required')
    return fields[0]


def _material(node,name,temperature):
    table=native_material_table([f.values for f in node.fields if f.key==name])
    if table.axis is None:raise ValueError('Explicit '+name+' table required')
    return table.sample(temperature).values


def source_anchor_stiffness(model):
    """Reader9a6550 maps RingAndRim[1] directly to profile+c8."""
    model.require_valid();result=[]
    for node in model.nodes:
        pair=_field(node,'RingAndRim')
        if len(pair)!=2 or not all(map(math.isfinite,pair)):raise ValueError('Finite RingAndRim pair required')
        result.append(pair[1])
    return tuple(result)


def source_plane_coefficients(model,positions,*,temperature,sections,layers,prior_values=None):
    """Use first-sector outer-layer neighbour positions and current tread E."""
    model.require_valid();p=tuple(_vector(row) for row in positions);count=len(model.nodes)
    if any(not isinstance(x,int) or x<1 for x in (sections,layers)) or len(p)!=sections*layers*count:
        raise ValueError('Native source/state dimensions required')
    if not math.isfinite(temperature):raise ValueError('Finite temperature required')
    prior=(None,)*count if prior_values is None else tuple(prior_values)
    if len(prior)!=count:raise ValueError('Prior coefficient count mismatch')
    stencil=((1,0),(1,1),(0,1),(-1,1),(-1,0),(-1,-1),(0,-1),(1,-1))
    def index(section,node):return (((section%sections)*layers+layers-1)*count+node)
    output=[]
    for i,node in enumerate(model.nodes):
        section=next(s for s in model.sections if s.ordinal==node.section_ordinal)
        depths=[strict_numbers(a.raw_value) for a in section.assignments if a.key=='TreadDepth']
        if len(depths)!=1:raise ValueError('Exactly one explicit TreadDepth required')
        depth=depths[0]
        if len(depth)!=1:raise ValueError('Scalar TreadDepth required')
        young=_material(node,'TreadMaterial',temperature)[1] if depth[0]>0 else None
        neighbors=tuple(p[index(ds,i+dn)] if 0<=i+dn<count else None for ds,dn in stencil)
        output.append(plane_coefficient(p[index(0,i)],neighbors,depth[0],young,prior=prior[i]))
    return tuple(output)


def source_bulk_groups(model,positions,*,temperature,sections,layers):
    """Current material E/nu and reference/current density scale for every cell.

    Returns (eight dispatch groups, per-profile-interval material intermediates).
    No native snapshot is required. Reference positions are caller-supplied
    initialized geometry, preserved separately from later deformed positions.
    """
    model.require_valid();p=tuple(_vector(row) for row in positions);count=len(model.nodes)
    if len(p)!=sections*layers*count:raise ValueError('Native source/state dimensions required')
    if not math.isfinite(temperature):raise ValueError('Finite temperature required')
    reference=[_material(node,'BulkMaterial',298.15) for node in model.nodes]
    current=[_material(node,'BulkMaterial',temperature) for node in model.nodes]
    pairs=tuple(bulk_pair(reference[i],reference[i+1],current[i],current[i+1]) for i in range(count-1))
    prepared=[]
    for ids in bulk_cells(profile_count=count,section_count=sections,layer_count=layers):
        material=pairs[ids[0]%count];cp=tuple(p[i] for i in ids)
        records=initialize_hex(cp,material.young_modulus,material.poisson_ratio,material.thermal_scale)
        prepared.append(PreparedBulkCell(ids,cp,material.thermal_scale,records))
    return group_bulk_cells(prepared,profile_count=count,layers=layers,sections=sections),pairs
