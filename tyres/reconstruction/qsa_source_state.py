"""Reusable source-prepared initial state for bounded relaxation workflows."""
from dataclasses import dataclass,replace
import math
from .qsa_source_init import initialize_source
from .qsa_geometry import geometry_from_tgm
from .qsa_preparation import source_anchor_stiffness,source_bulk_groups,source_plane_coefficients,source_link_transition
from .qsa_force_assembly import assemble_forces
from .qsa_step import StepState,GasSettings
from .qsa_air_volume import air_volume


@dataclass(frozen=True)
class PreparedSourceState:
    state: StepState
    assembly_inputs: dict
    gas: GasSettings
    source_sha256: str
    require_noncontact: bool
    bulk_pairs: tuple
    source_transition: object
    transition_is_override: bool
    plane_magnitudes: tuple = ()


def prepare_source_state(model,settings,*,axisymmetric=False):
    """Prepare once; explicit scenario controls use the single-step JSON schema."""
    temperature=settings['carcass_temperature_k'];source=initialize_source(model,temperature=temperature)
    geometry=geometry_from_tgm(model);inner=tuple(g.inner for g in geometry);outer=tuple(g.outer for g in geometry)
    p=source['positions'];m=source['masses'];sections=source['sections'];layers=source['layers'];n=len(inner)
    source_transition=source_link_transition(model)
    transition_values=(settings['compression_fraction'],settings['tension_fraction'],settings['transition_blend'])
    transition_is_override=transition_values!=(source_transition.compression_fraction,source_transition.tension_fraction,source_transition.blend)
    compression,tension,blend=transition_values if transition_is_override else (source_transition.compression_fraction,source_transition.tension_fraction,source_transition.blend)
    if any(not math.isfinite(x) or x<=0 for x in m):raise ValueError('Positive finite prepared masses required')
    def coefficients(value):
        values=(float(value),)*n if isinstance(value,(int,float)) else tuple(map(float,value))
        if len(values)!=n or any(not math.isfinite(x) or x<0 for x in values):raise ValueError('Nonnegative finite per-profile coefficients required')
        return values
    anchors=source_anchor_stiffness(model) if settings['anchor_stiffness']=='source_ring_and_rim' else coefficients(settings['anchor_stiffness'])
    groups,pairs=source_bulk_groups(model,p,temperature=temperature,sections=sections,layers=layers)
    if settings['plane_stiffness']=='source_tread':
        plane=tuple(x.stiffness for x in source_plane_coefficients(model,p,temperature=temperature,sections=sections,layers=layers))
    else:plane=(0.,)*n if settings['plane_stiffness'] is None else coefficients(settings['plane_stiffness'])
    links=[]
    for profile in range(n):
        row=[]
        for direction in range(8 if axisymmetric else 4):
            link=source['links'].get((profile,direction))
            row.append(None if link is None else dict(rest_length=link.rest_length_a,tension_stiffness=link.tension_stiffness,
                compression_stiffness=link.compression_stiffness,damping=link.damping,bypass_transition=link.bypass_transition,
                tension_fraction=tension,compression_fraction=compression,blend=blend))
        links.append(tuple(row))
    inputs=dict(inner_geometry=inner,outer_geometry=outer,layers=layers,sections=sections,link_coefficients=links,
                anchor_stiffness=anchors,plane_stiffness=plane,plane_normal=tuple(settings['plane_normal']),
                outer_pressure=settings['outer_pressure_pa'],target_x=settings['target_x'],target_z=settings['target_z'],
                angular_speed=settings['angular_speed_rad_s'],rotational_blend=settings['rotational_blend'],
                selected_force=tuple(settings['selected_force']),selected_torque=tuple(settings['selected_torque']),reference_geometry=settings['reference_geometry'])
    gas=GasSettings(**settings['gas']);v=((0.,0.,0.),)*len(p)
    state=StepState(p,v,v,m,groups,settings['ramp'],settings['step_counter'],settings['damping'],settings['plane_offset'],tuple(settings['patch_force']),settings['width_parameter'])
    if settings['plane_stiffness'] is None:
        from .qsa_relaxation_driver import require_noncontact
        require_noncontact(state,inputs)
    contact=()
    if axisymmetric:
        from .qsa_axisymmetric import assemble_axisymmetric
        inputs.pop('rotational_blend') # native axisymmetric branch has no blend
        volume=None if gas.fixed_pressure else air_volume(p,[x[0] for x in inner],section_count=sections,layer_count=layers,rim_volume=gas.rim_volume,axisymmetric=True)
        if volume is not None and (not math.isfinite(volume.volume) or volume.volume<=0):raise ValueError('Positive gas volume required')
        pressure=gas.pressure_pa if gas.fixed_pressure else (gas.moles*8.31447215*gas.temperature_k)/volume.volume
        assembly=assemble_axisymmetric(p,v,m,bulk_groups=groups,plane_offset=state.plane_offset,
            patch_force=state.patch_force,width_parameter=state.width_parameter,inner_pressure=pressure,
            existing_forces=v,existing_plane_magnitudes=(0.,)*len(p),refresh_rotations=False,capture_stages=False,**inputs)
        state=replace(state,forces=assembly.forces,patch_force=assembly.feedback.patch_force,width_parameter=assembly.feedback.width_parameter)
        contact=assembly.plane_magnitudes
    else:
        from .qsa_relaxation_driver import refresh_observation
        state,_,_=refresh_observation(state,assembly_inputs=inputs,gas=gas)
    return PreparedSourceState(state,inputs,gas,model.sha256,settings['plane_stiffness'] is None,pairs,source_transition,transition_is_override,contact)
