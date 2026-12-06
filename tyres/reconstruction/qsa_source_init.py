"""TGM-driven ply scheduling and native bulk/ply mass initialization9917e0.

Algorithm-level reconstruction. Some inlined ply arithmetic is represented by
997350's shared formula; last-bit equality to every inlined branch is not claimed.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import math
from dataclasses import replace
try:
    from .qsa_geometry import geometry_from_tgm
    from .qsa_native_crt_trig import sin_cos as section_sin_cos
    from .qsa_initialization import build_mesh,finalize_link
    from .qsa_material import native_material_table
    from .qsa_ply import ProfileAccumulator,LinkSlot,accumulate_ply,geometric_ply_weight
    from .qsa_bulk import hex_mass_contributions
except ImportError:
    from qsa_geometry import geometry_from_tgm
    from qsa_native_crt_trig import sin_cos as section_sin_cos
    from qsa_initialization import build_mesh,finalize_link
    from qsa_material import native_material_table
    from qsa_ply import ProfileAccumulator,LinkSlot,accumulate_ply,geometric_ply_weight
    from qsa_bulk import hex_mass_contributions


def ply_schedule(angle,flags,lengths,weights):
    return tuple((direction,weight) for direction,weight,_ in
                 ply_schedule_with_volume_mode(angle,flags,lengths,weights))


def ply_schedule_with_volume_mode(angle,flags,lengths,weights):
    """9917e0's ply direction and branch-specific current-volume arithmetic.

    The low-angle branch of flag 2 uses division (997350 for direction 1,
    inlined divsd for directions 0/2). Other branches multiply by a prepared
    density reciprocal. The branch matters for last-bit rest-length parity.
    """
    a=lengths[2] or lengths[0];b=lengths[6] or lengths[0]
    boundaries=(math.atan2(a,lengths[0]),math.atan2(a,-lengths[4]),
                math.atan2(b,lengths[4]),math.atan2(b,-lengths[0]))
    result=[]
    for bit,dirs,low,high in ((2,(0,1,2,3,4),boundaries[0],boundaries[1]),
                              (1,(4,5,6,7,0),boundaries[2],boundaries[3])):
        if not flags&bit:continue
        anchors=(0.,low,math.pi*.5,high,math.pi)
        interval=3 if angle>=high else 2 if angle>=math.pi*.5 else 1 if angle>=low else 0
        fraction=(angle-anchors[interval])/(anchors[interval+1]-anchors[interval])
        first,second=dirs[interval:interval+2]
        divide=bit==2 and angle<math.pi*.5
        result.extend(((first,(1.-fraction)*weights[first],divide),
                       (second,weights[second]*fraction,divide)))
    return tuple(result)


_bulk_mesh = ContextVar("qsa_source_bulk_mesh", default=None)


@contextmanager
def source_mass_scope(model, constructor):
    """Use a verified optional constructor only for this model in this execution context."""
    token = _bulk_mesh.set((model, constructor) if constructor is not None else None)
    try:
        yield
    finally:
        _bulk_mesh.reset(token)


def initialize_source(model,*,temperature=298.15,section_count=None,layer_count=None):
    model.require_valid()
    try:
        from .tgm_input import strict_numbers
    except ImportError:
        from tgm_input import strict_numbers
    qsa={a.key:a.raw_value for s in model.sections if s.name=='QuasiStaticAnalysis' for a in s.assignments}
    def dimension(override,key):
        raw=strict_numbers(qsa[key]) if override is None else (override,)
        if len(raw)!=1 or isinstance(raw[0],bool) or not isinstance(raw[0],(int,float)) or not math.isfinite(raw[0]) or raw[0]!=int(raw[0]) or raw[0]<=0:
            raise ValueError(f'{key} must be a positive integer')
        return int(raw[0])
    sections=dimension(section_count,'NumSections');layers=dimension(layer_count,'NumLayers')
    if sections<3:raise ValueError('At least three sections required')
    if not math.isfinite(temperature) or temperature<=0:raise ValueError('Positive finite Kelvin temperature required')
    if layers<2:raise NotImplementedError('Bulk/ply mass initialization currently requires two or more layers')
    if any(('mirror' in s.name.casefold() or 'inlay' in s.name.casefold() or
            any('mirror' in a.key.casefold() or 'inlay' in a.key.casefold()
                for a in s.assignments)) for s in model.sections):
        raise NotImplementedError('Mirror directives require native expansion before this source initializer')
    displace=strict_numbers(qsa.get('DisplaceBulkMassWithPly','0'))[0]
    geometry=geometry_from_tgm(model);inner=[g.inner for g in geometry];outer=[g.outer for g in geometry];n=len(inner)
    angle=6.283185307179586/sections;sine,cosine=section_sin_cos(angle)
    profiles=[];vectors=[];weights=[]
    for i,(x,r) in enumerate(inner):
        def neighbor(di,ds):
            if not 0<=i+di<n:return (0.,0.,0.)
            nx,nr=inner[i+di]
            return (nx-x,nr*(cosine if ds else 1.)-r,nr*sine*ds)
        v=(neighbor(0,1),neighbor(1,1),neighbor(1,0),neighbor(1,-1),
           neighbor(0,-1),neighbor(-1,-1),neighbor(-1,0),neighbor(-1,1))
        lengths=tuple(math.sqrt(p[0]*p[0]+p[1]*p[1]+p[2]*p[2]) for p in v)
        profiles.append(ProfileAccumulator([LinkSlot(length) for length in lengths]));vectors.append(v)
        # Native neighbors passed to projected-width helper, including axis
        # directions bounding each diagonal.
        cardinal=((2,6),(2,0),(4,0),(4,2),(6,2),(6,4),(0,4),(0,6))
        weights.append(tuple(geometric_ply_weight(v[d],v[(d-1)%8],v[(d+1)%8],v[c],v[e]) for d,(c,e) in enumerate(cardinal)))
    bulk=[]
    for i,node in enumerate(model.nodes):
        bulk.append(native_material_table([f.values for f in node.fields if f.key=='BulkMaterial']))
        plies=[];current=None
        for f in node.fields:
            if f.key=='PlyParams':
                current=[f.values,[]];plies.append(current)
            elif f.key=='PlyMaterial':
                if current is None:raise ValueError('Ply material without parameters')
                current[1].append(f.values)
        for (degrees,thickness,flags),rows in plies:
            table=native_material_table(rows);reference=table.sample(298.15).values;material=table.sample(temperature).values
            for direction,weight,divide_volume in ply_schedule_with_volume_mode(degrees*0.017453292519943295,int(flags),[s.rest_length for s in profiles[i].slots],weights[i]):
                if profiles[i].slots[direction].rest_length==0:
                    # Native absent-end slot performs0/0 but does not store
                    # stiffness; volume increments are zero. Avoid Python0/0.
                    continue
                accumulate_ply(profiles,i,direction,weight,thickness,reference,material,
                               divide_current_volume=divide_volume)
    def index(s,l,p):return ((s%sections)*layers+l)*n+p
    scoped = _bulk_mesh.get()
    native = scoped[1](inner, outer, sections, layers, bulk) if scoped is not None and scoped[0] is model else None
    if native is None:
        mesh=build_mesh(inner,outer,section_count=sections,layer_count=layers)
        positions=tuple(p.position for p in mesh);masses=[1.1754943508222875e-38]*len(mesh);volumes=[0.]*len(mesh)
        for s in range(sections):
            for layer in range(layers-1):
                for p in range(n-1):
                    ids=(index(s,layer,p),index(s,layer,p+1),index(s,layer+1,p),index(s,layer+1,p+1),
                         index(s+1,layer,p),index(s+1,layer,p+1),index(s+1,layer+1,p),index(s+1,layer+1,p+1))
                    density=(bulk[p+1].sample(298.15).values[0]+bulk[p].sample(298.15).values[0])*.5
                    m,v=hex_mass_contributions([positions[j] for j in ids],density,initial_masses=[masses[j] for j in ids],initial_volumes=[volumes[j] for j in ids])
                    for j,mass,volume in zip(ids,m,v):masses[j]=mass;volumes[j]=volume
    else:
        positions, masses, volumes = native
    for s in range(sections):
        for p in range(n):
            j=index(s,0,p)
            masses[j]=(1.-(profiles[p].reference_volume/volumes[j])*displace)*masses[j]+profiles[p].mass
    finalized={}
    for p in range(n):
        for d in range(4 if p<n-1 else 1):
            other=p if d==0 else p+1;opposite=(d+4)%8
            a=profiles[p].slots[d];b=profiles[other].slots[opposite]
            link=finalize_link(a.tension,b.tension,a.compression,b.compression,masses[p],masses[other],a.rest_length,b.rest_length,
                               a.reference_volume_sum,b.reference_volume_sum,a.current_volume_sum,b.current_volume_sum)
            finalized[(p,d)]=link
            finalized[(other,opposite)]=replace(link,rest_length_a=link.rest_length_b,rest_length_b=link.rest_length_a)
    return {'positions':positions,'masses':tuple(masses),'bulk_node_volumes':tuple(volumes),
            'profiles':profiles,'links':finalized,'geometry_weights':tuple(weights),'sections':sections,'layers':layers}
