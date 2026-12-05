"""Optional batch-dispatch version of the established non-axisymmetric step.

Temporary separate module leaves active checkpoint source hashes unchanged.

No GUI/frame scheduler, automatic test driver, or missing material inference.
"""
from dataclasses import dataclass, replace
import math
from .qsa_air_volume import air_volume
from .qsa_force_assembly_batched import assemble_forces
from .qsa_relaxation import relaxation_step, update_plane_load_control


@dataclass(frozen=True)
class GasSettings:
    fixed_pressure: bool
    pressure_pa: float
    moles: float
    temperature_k: float
    rim_volume: float


@dataclass(frozen=True)
class StepState:
    positions: tuple
    velocities: tuple
    forces: tuple
    masses: tuple
    bulk_groups: tuple
    ramp: float
    step_counter: int
    damping: float
    plane_offset: float
    patch_force: tuple
    width_parameter: float


@dataclass(frozen=True)
class StepResult:
    state: StepState
    previous_forces: tuple
    pressure_pa: float
    gas_volume: object
    effective_dt: float
    refresh_rotations: bool
    measured_contact_load: float
    assembly: object


def nonaxisymmetric_step(state, *, assembly_inputs, gas, step_factor, time_scale,
                        auto_damping=False, goal_load=0., capture_stages=True):
    """Native step order with pre-step gas volume and old-force history.

    assembly_inputs contains geometry, dimensions and prepared coefficients plus
    static external load settings. Dynamic state/pressure/refresh keys must not
    be supplied there. Gas pressure is passed raw to inner pressure; no gauge
    subtraction or ambient-pressure inference is performed.
    step_factor maps QSA+10 and time_scale QSA+8; both must be explicit.
    """
    if not isinstance(state.step_counter,int) or not 0<=state.step_counter<=0xffffffff:
        raise ValueError('Native uint32 step counter required')
    if not math.isfinite(state.ramp) or not 0<=state.ramp<=1:
        raise ValueError('Finite ramp in [0,1] required')
    reserved={'positions','velocities','masses','bulk_groups','plane_offset','patch_force',
              'width_parameter','inner_pressure','refresh_rotations','capture_stages'}
    if reserved.intersection(assembly_inputs):
        raise ValueError('Dynamic state keys must not appear in assembly_inputs')
    # 9a3cd0 advances ramp before pressure/history/force work. The standalone
    # relaxation primitive repeats exactly this expression from the old ramp.
    advanced_ramp=min(state.ramp+.0002,1.)
    volume=None
    if gas.fixed_pressure:
        pressure=gas.pressure_pa
    else:
        volume=air_volume(state.positions,[p[0] for p in assembly_inputs['inner_geometry']],
                          section_count=assembly_inputs['sections'],layer_count=assembly_inputs['layers'],
                          rim_volume=gas.rim_volume,axisymmetric=False)
        if not math.isfinite(volume.volume) or volume.volume<=0.:
            raise ValueError('Positive finite gas volume required by offline step wrapper')
        if not math.isfinite(gas.moles) or gas.moles<0 or not math.isfinite(gas.temperature_k) or gas.temperature_k<=0:
            raise ValueError('Finite nonnegative moles and positive temperature required')
        pressure=(gas.moles*8.31447215*gas.temperature_k)/volume.volume
    if not math.isfinite(pressure): raise ValueError('Finite native pressure required')
    previous=tuple(tuple(row) for row in state.forces)
    counter=(state.step_counter+1)&0xffffffff
    refresh=(counter&0x1f)==0
    assembly=assemble_forces(state.positions,state.velocities,state.masses,
                             bulk_groups=state.bulk_groups,plane_offset=state.plane_offset,
                             patch_force=state.patch_force,width_parameter=state.width_parameter,
                             inner_pressure=pressure,refresh_rotations=refresh,
                             capture_stages=capture_stages,**assembly_inputs)
    movement=relaxation_step(state.positions,state.velocities,previous,assembly.forces,state.masses,
                             step_factor=step_factor,time_scale=time_scale,ramp=state.ramp,
                             damping=state.damping,auto_damping=auto_damping,axisymmetric=False)
    if movement.ramp!=advanced_ramp: raise AssertionError('Ramp primitive diverged from native step')
    # Controller samples contact forces from assembly, not positions after drift.
    measured=0.
    for value in assembly.plane_magnitudes: measured=measured+value
    offset=update_plane_load_control(state.plane_offset,goal_load,measured)
    updated=replace(state,positions=movement.positions,velocities=movement.velocities,
                    forces=assembly.forces,bulk_groups=assembly.bulk_groups,ramp=movement.ramp,
                    step_counter=counter,damping=movement.damping,plane_offset=offset,
                    patch_force=assembly.feedback.patch_force,width_parameter=assembly.feedback.width_parameter)
    return StepResult(updated,previous,pressure,volume,movement.effective_dt,refresh,measured,assembly)
