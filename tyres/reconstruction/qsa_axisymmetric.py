"""Native ModMode 0b7280 axisymmetric assembly; full allocated arrays are retained.

Evidence: references/rf2-reconstruction/qsa-axisymmetric-assembly.md.
This is a separate seven-link/two-sector traversal, not scaled full assembly.
"""
from dataclasses import replace
import math
from .qsa_force_assembly import ForceAssemblyResult
from .qsa_initial_forces import _inputs, selection_descriptor
from .qsa_feedback import feedback_prepare
from .qsa_bulk import update_hex_rotations, hex_force_step
from .qsa_links import accumulate_link
from .qsa_pressure import pressure_quad, plane_penalty


def axisymmetric_reciprocals(positions,masses,geometry,*,layers,sections,selection,reference_geometry=False):
    """0b9a40: sector-zero outer nodes only, patch Ixyz/m, selected Ixyz/m."""
    n=len(geometry); sums=[0.]*8
    weight=selection.edge_fraction if selection.edge in (0,sections) else 1.
    for node,(gx,gy) in enumerate(geometry):
        if gy>=selection.radial_cutoff: continue
        i=(layers-1)*n+node; x,y,z=positions[i]; m=masses[i]
        if reference_geometry: x,y,z=gx,gy,0.
        values=((y*y+z*z)*m,(x*x+z*z)*m,(x*x+y*y)*m,m)
        for k,value in enumerate(values):
            sums[k]+=weight*m if k==3 else value*weight
            sums[k+4]+=value
    return tuple(1./x if x else math.inf for x in sums)


def assemble_axisymmetric(positions,velocities,masses,inner_geometry,outer_geometry,*,
        layers,sections,bulk_groups,link_coefficients,anchor_stiffness,plane_stiffness,
        plane_normal,plane_offset,inner_pressure,outer_pressure,existing_forces,
        existing_plane_magnitudes,target_x=0.,target_z=0.,patch_force=(0.,0.),
        width_parameter=0.,angular_speed=0.,selected_force=(0.,0.,0.),
        selected_torque=(0.,0.,0.),reference_geometry=False,refresh_rotations=True,
        capture_stages=True,rsqrtss=None,_validated=False,bulk_force_kernel=None,bulk_topology=None):
    """Eight coefficient slots per profile, including the reversed native slots.

    Inactive force/contact slots must be supplied explicitly: native leaves them
    intact except where bulk, link and pressure endpoint accumulation writes.
    """
    inner=tuple(map(tuple,inner_geometry)); outer=tuple(map(tuple,outer_geometry)); n=len(outer)
    if any(len(row)!=2 or not all(map(math.isfinite,row)) for row in inner+outer):
        raise ValueError('Finite geometry pairs required')
    if layers<2 or sections<3 or n<2 or len(inner)!=n:
        raise ValueError('Require >=2 layers/profiles and >=3 sections')
    if len(positions)!=n*layers*sections or len(velocities)!=len(positions) or len(masses)!=len(positions):
        raise ValueError('Full section/layer/profile dimensions must match every step')
    if _validated:
        p,m,g,v=positions,masses,tuple(x[1] for x in outer),velocities
    else:
        p,m,g=_inputs(positions,masses,[x[1] for x in outer],layers,sections)
        v,_,_=_inputs(velocities,masses,g,layers,sections)
    forces=list(map(tuple,existing_forces)); magnitudes=list(existing_plane_magnitudes)
    if len(forces)!=len(p) or len(magnitudes)!=len(p): raise ValueError('Full carried force/contact arrays required')
    if not _validated and (any(len(row)!=3 or not all(map(math.isfinite,row)) for row in forces) or not all(map(math.isfinite,magnitudes))):
        raise ValueError('Finite carried force/contact arrays required')
    if len(link_coefficients)!=n or any(len(row)!=8 for row in link_coefficients):
        raise ValueError('Eight explicit directional link slots per profile required')
    if len(anchor_stiffness)!=n or len(plane_stiffness)!=n: raise ValueError('One coefficient per profile required')
    def idx(s,l,k):return ((s%sections)*layers+l)*n+k
    feedback=feedback_prepare(p,v,m,g,layers=layers,sections=sections,target_x=target_x,target_z=target_z,
        patch_force=patch_force,width_parameter=width_parameter,plane_offset=plane_offset,_validated=_validated)
    selection=selection_descriptor(g,feedback.width_parameter)
    r=axisymmetric_reciprocals(p,m,outer,layers=layers,sections=sections,selection=selection,reference_geometry=reference_geometry)
    inv=1./sections; w=selection.edge_fraction if selection.edge in (0,sections) else 1.
    for layer in range(layers):
        for node in range(n):
            i=idx(0,layer,node); mass=m[i]; x,y,z=p[i]
            fx=0.; fy=mass*angular_speed*angular_speed*y; fz=0.
            if layer==layers-1 and g[node]<selection.radial_cutoff:
                patch=r[3]*w*mass; scale=r[7]*mass
                fx=feedback.patch_force[0]*patch+scale*inv*selected_force[0]
                fy=fy+patch*0.+scale*inv*selected_force[1]
                fz=patch*feedback.patch_force[1]+0.+scale*inv*selected_force[2]
                if reference_geometry:x,y,z=outer[node][0],outer[node][1],0.
                if 0.<(y*y+z*z)*mass:
                    q=inv*selected_torque[0]*r[4]*mass
                    fx+=q*0.;fy+=q*-z;fz+=q*y
                if 0.<(x*x+z*z)*mass:
                    q=r[5]*inv*selected_torque[1]*mass
                    fx+=q*z;fy+=q*0.;fz+=q*-x
                if 0.<(x*x+y*y)*mass:
                    q=r[6]*inv*selected_torque[2]*mass
                    fx+=q*-y;fy+=q*x;fz+=q*0.
            forces[i]=(fx,fy,fz)
    stages={}
    def snap(name):
        if capture_stages: stages[name]=tuple(forces)
    snap('initial')
    groups=[list(group) for group in bulk_groups]
    if bulk_topology is None:
        cells={}
        if len(groups)!=8:raise ValueError('Eight prepared bulk groups required')
        for color,group in enumerate(groups):
            for j,cell in enumerate(group):
                if len(cell.nodes)!=8 or any(not isinstance(i,int) or not 0<=i<len(p) for i in cell.nodes):
                    raise ValueError('Eight valid bulk endpoint indices required')
                if cell.nodes[0] in cells: raise ValueError('Duplicate bulk cell')
                cells[cell.nodes[0]]=(color,j)
    else:
        bulk_topology.validate(groups,len(p))
        cells=bulk_topology.index()
    for sector in (0,sections-1):
        for layer in range(layers-1):
            for node in range(n-1):
                key=idx(sector,layer,node)
                if key not in cells:raise ValueError('Missing adjacent-sector prepared bulk cell')
                color,j=cells[key]; cell=groups[color][j]; cp=tuple(p[i] for i in cell.nodes)
                records=update_hex_rotations(cp,cell.tetra_records,rsqrtss=rsqrtss) if refresh_rotations else cell.tetra_records
                groups[color][j]=replace(cell,tetra_records=records)
                values=(hex_force_step if bulk_force_kernel is None else bulk_force_kernel)(cp,cell.reference_positions,cell.thermal_scale,records,[forces[i] for i in cell.nodes])
                for i,value in zip(cell.nodes,values):forces[i]=value
        snap('bulk_sector_'+str(sector))
    directions=((1,0),(1,1),(0,1),(-1,1),(-1,0),(-1,-1),(0,-1),(1,-1))
    for node in range(n):
        a=idx(0,0,node)
        for direction in (7,0,1,2,3,4,5):
            ds,dn=directions[direction]
            if not 0<=node+dn<n:continue
            b=idx(ds,0,node+dn); coefficients=link_coefficients[node][direction]
            if coefficients is None:raise ValueError('Missing nonnull link coefficient')
            forces[a],forces[b]=accumulate_link(p[a],p[b],v[a],v[b],forces[a],forces[b],**coefficients)
    snap('inner_links')
    for sector in (sections-1,0):
        for layer in (0,layers-1):
            pressure=-inner_pressure if layer==0 else outer_pressure
            for node in range(n-1):
                quad=(idx(sector,layer,node),idx(sector+1,layer,node),idx(sector+1,layer,node+1),idx(sector,layer,node+1))
                result=pressure_quad(*(p[i] for i in quad),pressure,[forces[i] for i in quad])
                for i,value in zip(quad,result):forces[i]=value
        snap('pressure_sector_'+str(sector))
    for node in range(n):
        k=anchor_stiffness[node]
        if k!=0.:
            for layer in range(layers):
                i=idx(0,layer,node); f=layer/(layers-1)
                x=(outer[node][0]-inner[node][0])*f+inner[node][0]
                y=(outer[node][1]-inner[node][1])*f+inner[node][1]
                forces[i]=((x-p[i][0])*k+forces[i][0],k*(y-p[i][1])+forces[i][1],k*(y*0.-p[i][2])+forces[i][2])
    snap('anchors')
    for node in range(n):
        i=idx(0,layers-1,node)
        forces[i],magnitudes[i]=plane_penalty(p[i],plane_normal,plane_offset,plane_stiffness[node],forces[i])
    snap('outer_plane')
    return ForceAssemblyResult(tuple(forces),tuple(magnitudes),feedback,selection,r,tuple(map(tuple,groups)),stages)


def axisymmetric_step(state,*,assembly_inputs,gas,step_factor,time_scale,
        previous_plane_magnitudes,auto_damping=False,goal_load=0.,capture_stages=True,_validated=False):
    """9a3cd0 active sector update and two-neighbor synchronization.

    Return StepResult; carry result.assembly.plane_magnitudes into the next call.
    previous_forces contains only the active history slots actually copied.
    """
    from .qsa_step import StepResult
    from .qsa_air_volume import air_volume
    from .qsa_relaxation import relaxation_step,synchronize_axisymmetric_neighbors,update_plane_load_control
    if not isinstance(state.step_counter,int) or not 0<=state.step_counter<=0xffffffff:
        raise ValueError('Native uint32 counter required')
    if not math.isfinite(state.ramp) or not 0<=state.ramp<=1:raise ValueError('Ramp in [0,1] required')
    count=len(assembly_inputs['outer_geometry']); layers=assembly_inputs['layers']; sections=assembly_inputs['sections']
    active=count*layers; volume=None
    if gas.fixed_pressure:pressure=gas.pressure_pa
    else:
        volume=air_volume(state.positions,[p[0] for p in assembly_inputs['inner_geometry']],
            section_count=sections,layer_count=layers,rim_volume=gas.rim_volume,axisymmetric=True)
        if not math.isfinite(volume.volume) or volume.volume<=0:raise ValueError('Positive finite gas volume required')
        if not math.isfinite(gas.moles) or gas.moles<0 or not math.isfinite(gas.temperature_k) or gas.temperature_k<=0:
            raise ValueError('Nonnegative finite moles and positive temperature required')
        pressure=(gas.moles*8.31447215*gas.temperature_k)/volume.volume
    if not math.isfinite(pressure):raise ValueError('Finite pressure required')
    previous=tuple(state.forces[:active]); counter=(state.step_counter+1)&0xffffffff; refresh=(counter&31)==0
    assembly=assemble_axisymmetric(state.positions,state.velocities,state.masses,
        bulk_groups=state.bulk_groups,plane_offset=state.plane_offset,patch_force=state.patch_force,
        width_parameter=state.width_parameter,inner_pressure=pressure,refresh_rotations=refresh,
        capture_stages=capture_stages,existing_forces=state.forces,
        existing_plane_magnitudes=previous_plane_magnitudes,_validated=_validated,**assembly_inputs)
    move=relaxation_step(state.positions[:active],state.velocities[:active],previous,assembly.forces[:active],state.masses[:active],
        step_factor=step_factor,time_scale=time_scale,ramp=state.ramp,damping=state.damping,
        auto_damping=auto_damping,axisymmetric=True,damping_velocities=state.velocities,_validated_damping=_validated)
    positions,velocities=synchronize_axisymmetric_neighbors(move.positions+state.positions[active:],
        move.velocities+state.velocities[active:],profile_count=count,layer_count=layers,section_count=sections,_validated=_validated)
    measured=0.
    for value in assembly.plane_magnitudes:measured+=value
    updated=replace(state,positions=positions,velocities=velocities,forces=assembly.forces,
        bulk_groups=assembly.bulk_groups,ramp=move.ramp,step_counter=counter,damping=move.damping,
        plane_offset=update_plane_load_control(state.plane_offset,goal_load,measured),
        patch_force=assembly.feedback.patch_force,width_parameter=assembly.feedback.width_parameter)
    return StepResult(updated,previous,pressure,volume,move.effective_dt,refresh,measured,assembly)
