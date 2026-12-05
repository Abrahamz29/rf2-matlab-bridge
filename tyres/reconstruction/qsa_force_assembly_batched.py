"""Optional whole-mesh dispatch of the existing ordered QSA assembly.

Temporary separate module preserves hash-bound active source checkpoints.
Only the bulk loop differs from qsa_force_assembly.py; consolidate after
checkpoint migration. All other stages and return types remain shared.

Material/ply initialization and solver time stepping remain outside this API.
Bulk groups must already follow the native eight-color dispatch schedule.
"""
from dataclasses import dataclass, replace
import math
from .qsa_feedback import feedback_prepare
from .qsa_initial_forces import selection_descriptor, distribution_reciprocals, initial_forces, _inputs
from .qsa_bulk import hex_force_step, update_hex_rotations
from .qsa_links import accumulate_link
from .qsa_pressure import pressure_quad, anchor_force, plane_penalty
from .qsa_initialization import bulk_cells


@dataclass(frozen=True)
class PreparedBulkCell:
    nodes: tuple
    reference_positions: tuple
    thermal_scale: float
    tetra_records: tuple


@dataclass(frozen=True)
class ForceAssemblyResult:
    forces: tuple
    plane_magnitudes: tuple
    feedback: object
    selection: object
    reciprocals: tuple
    bulk_groups: tuple
    stages: dict


def group_bulk_cells(cells, *, profile_count, layers, sections):
    """9917e0: color=(profile&1)+2*(layer&1)+4*(section&1).

    Input must be native section/layer/profile cell order; grouping preserves
    insertion order. 0ba210 visits colors0..7, parallelizing within each color.
    This offline implementation visits each group's cells serially.
    """
    expected=bulk_cells(profile_count=profile_count,section_count=sections,layer_count=layers)
    cells=tuple(cells)
    if len(cells)!=len(expected) or any(tuple(cell.nodes)!=nodes for cell,nodes in zip(cells,expected)):
        raise ValueError('Prepared cells must match complete native section/layer/profile cell order')
    groups=[[] for _ in range(8)]; i=0
    for section in range(sections):
        for layer in range(layers-1):
            for node in range(profile_count-1):
                groups[(node&1)+2*(layer&1)+4*(section&1)].append(cells[i]); i+=1
    return tuple(tuple(group) for group in groups)


def assemble_forces(positions,velocities,masses,inner_geometry,outer_geometry,*,
                    layers,sections,bulk_groups,link_coefficients,anchor_stiffness,
                    plane_stiffness,plane_normal,plane_offset,inner_pressure,outer_pressure,
                    target_x=0.,target_z=0.,patch_force=(0.,0.),width_parameter=0.,
                    angular_speed=0.,rotational_blend=0.,selected_force=(0.,0.,0.),
                    selected_torque=(0.,0.,0.),reference_geometry=False,
                    refresh_rotations=True,capture_stages=True,rsqrtss=None,bulk_force_kernel=None,stage_kernel=None,bulk_batch_kernel=None):
    """Run initial â†’ eight bulk groups â†’ inner links â†’ pressure â†’ anchors â†’ plane.

    link_coefficients is profile_count rows of four keyword dicts for
    accumulate_link. Boundary null neighbours are skipped; actual neighbours
    require explicit coefficients, even if stiffness is zero.
    The caller supplies complete prepared bulk groups, not guessed materials.
    """
    inner=tuple(tuple(map(float,v)) for v in inner_geometry)
    outer=tuple(tuple(map(float,v)) for v in outer_geometry)
    if len(inner)!=len(outer) or len(outer)<2 or any(len(v)!=2 or not all(map(math.isfinite,v)) for v in inner+outer):
        raise ValueError('Matching finite inner/outer geometry pairs required')
    if layers<2: raise ValueError('Native boundary-pressure traversal requires at least two layers')
    p,m,g=_inputs(positions,masses,[v[1] for v in outer],layers,sections)
    v,_,_=_inputs(velocities,masses,g,layers,sections)
    count=len(g); total=len(p)
    if len(link_coefficients)!=count or any(len(row)!=4 for row in link_coefficients):
        raise ValueError('Four prepared link slots per profile required')
    if len(anchor_stiffness)!=count or len(plane_stiffness)!=count:
        raise ValueError('One anchor and plane stiffness per profile required')
    groups=tuple(tuple(group) for group in bulk_groups)
    if len(groups)!=8: raise ValueError('Eight explicitly ordered bulk dispatch groups required')
    if sections<4 or sections%2:
        raise ValueError('Offline deterministic color assembly requires even section count >=4')
    for group in groups:
        for cell in group:
            if len(cell.nodes)!=8 or any(not isinstance(i,int) or not 0<=i<total for i in cell.nodes):
                raise ValueError('Each bulk cell needs eight valid state indices')
    expected=[[] for _ in range(8)]
    for nodes in bulk_cells(profile_count=count,section_count=sections,layer_count=layers):
        start=nodes[0]; section=start//(layers*count); layer=(start//count)%layers; profile=start%count
        expected[(profile&1)+2*(layer&1)+4*(section&1)].append(nodes)
    if any(tuple(tuple(cell.nodes) for cell in group)!=tuple(wanted) for group,wanted in zip(groups,expected)):
        raise ValueError('Bulk groups must contain every native cell in its verified color/insertion order')
    def index(s,l,n):return ((s%sections)*layers+l)*count+n
    feedback=feedback_prepare(p,v,m,g,layers=layers,sections=sections,target_x=target_x,target_z=target_z,
                              patch_force=patch_force,width_parameter=width_parameter,plane_offset=plane_offset)
    selection=selection_descriptor(g,feedback.width_parameter)
    refx=tuple(row[0] for row in outer) if reference_geometry else None
    reciprocals=distribution_reciprocals(p,m,g,layers=layers,sections=sections,selection=selection,reference_geometry_x=refx)
    forces=list(initial_forces(p,m,g,layers=layers,sections=sections,selection=selection,reciprocals=reciprocals,
                              angular_speed=angular_speed,rotational_blend=rotational_blend,
                              patch_force=feedback.patch_force,selected_force=selected_force,
                              selected_torque=selected_torque,reference_geometry_x=refx))
    stages={}
    def snapshot(name):
        if capture_stages: stages[name]=tuple(forces)
    snapshot('initial')
    if bulk_batch_kernel is None:
        updated=[]
        for color,group in enumerate(groups):
            next_group=[]
            for cell in group:
                cp=tuple(p[i] for i in cell.nodes)
                records=update_hex_rotations(cp,cell.tetra_records,rsqrtss=rsqrtss) if refresh_rotations else cell.tetra_records
                cell=replace(cell,tetra_records=records); next_group.append(cell)
                values=(hex_force_step if bulk_force_kernel is None else bulk_force_kernel)(cp,cell.reference_positions,cell.thermal_scale,records,[forces[i] for i in cell.nodes])
                for i,value in zip(cell.nodes,values): forces[i]=value
            updated.append(tuple(next_group)); snapshot(f'bulk_color_{color}')
    else:
        forces, updated, bulk_stages = bulk_batch_kernel(
            p, forces, bulk_groups, refresh_rotations=refresh_rotations,
            capture_stages=capture_stages)
        forces = list(forces)
        stages.update(bulk_stages)
    if stage_kernel is not None:
        forces=stage_kernel.links(p,v,forces,link_coefficients,count=count,layers=layers,sections=sections)
    else:
        for section in range(sections):
            for node in range(count):
                a=index(section,0,node)
                for slot,(ds,dn) in enumerate(((1,0),(1,1),(0,1),(-1,1))):
                    if node+dn>=count: continue
                    b=index(section+ds,0,node+dn)
                    coefficients=link_coefficients[node][slot]
                    if coefficients is None: raise ValueError('Missing prepared coefficient for a native nonnull link')
                    forces[a],forces[b]=accumulate_link(p[a],p[b],v[a],v[b],forces[a],forces[b],**coefficients)
    snapshot('inner_links')
    if stage_kernel is not None:
        forces=stage_kernel.pressure(p,forces,count=count,layers=layers,sections=sections,
                                     inner_pressure=inner_pressure,outer_pressure=outer_pressure)
    else:
        for section in range(sections):
            for layer in (0,layers-1):
                pressure=-inner_pressure if layer==0 else outer_pressure
                for node in range(count-1):
                    quad=(index(section,layer,node),index(section+1,layer,node),
                          index(section+1,layer,node+1),index(section,layer,node+1))
                    result=pressure_quad(*(p[i] for i in quad),pressure,[forces[i] for i in quad])
                    for i,value in zip(quad,result): forces[i]=value
    snapshot('boundary_pressure')
    for section in range(sections):
        for node in range(count):
            stiffness=anchor_stiffness[node]
            if stiffness!=0.:
                for layer in range(layers):
                    i=index(section,layer,node)
                    forces[i]=anchor_force(p[i],inner[node],outer[node],layer_index=layer,layer_count=layers,
                                           section_index=section,section_count=sections,stiffness=stiffness,initial_force=forces[i])
    snapshot('anchors')
    magnitudes=[0.]*total
    for section in range(sections):
        for node in range(count):
            i=index(section,layers-1,node)
            forces[i],magnitudes[i]=plane_penalty(p[i],plane_normal,plane_offset,plane_stiffness[node],forces[i])
    snapshot('outer_plane')
    return ForceAssemblyResult(tuple(forces),tuple(magnitudes),feedback,selection,reciprocals,tuple(updated),stages)
