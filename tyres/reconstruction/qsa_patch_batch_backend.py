"""Force-only UI getter for the optional whole-mesh Patch contact backend."""
from __future__ import annotations

from dataclasses import replace
import math

from .qsa_air_volume import air_volume
from .qsa_force_assembly_batched import assemble_forces


def refresh_observation_batched(state, *, assembly_inputs: dict, gas):
    """Recompute forces without time drift or rotation refresh."""
    pressure = gas.pressure_pa
    if not gas.fixed_pressure:
        volume = air_volume(
            state.positions,
            [geometry[0] for geometry in assembly_inputs['inner_geometry']],
            section_count=assembly_inputs['sections'],
            layer_count=assembly_inputs['layers'],
            rim_volume=gas.rim_volume).volume
        if not math.isfinite(volume) or volume <= 0:
            raise ValueError('Positive finite observation gas volume required')
        pressure = gas.moles * 8.31447215 * gas.temperature_k / volume
    assembly = assemble_forces(
        state.positions, state.velocities, state.masses,
        bulk_groups=state.bulk_groups, plane_offset=state.plane_offset,
        patch_force=state.patch_force, width_parameter=state.width_parameter,
        inner_pressure=pressure, refresh_rotations=False,
        capture_stages=False, **assembly_inputs)
    state = replace(state, forces=assembly.forces,
                    bulk_groups=assembly.bulk_groups,
                    patch_force=assembly.feedback.patch_force,
                    width_parameter=assembly.feedback.width_parameter)
    return state, pressure, assembly.plane_magnitudes
