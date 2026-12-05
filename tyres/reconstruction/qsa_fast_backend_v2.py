"""Optional Fast QSA backend with resident validated dynamic input arrays.

Numerical C kernels and operation order are unchanged. The cache only reuses
their finite position, velocity and force outputs on the next step/getter;
ordinary tuple states remain the checkpoint boundary and comparison surface.
"""
from __future__ import annotations

import ctypes as ct
from dataclasses import replace
import math

from .qsa_fast_backend import FastQsaBackend, _array, _vectors, _unpack
from .qsa_feedback import feedback_prepare
from .qsa_force_assembly_batched import ForceAssemblyResult
from .qsa_initial_forces import selection_descriptor
from .qsa_relaxation import update_plane_load_control
from .qsa_step_batched import StepResult


class FastQsaBackendV2(FastQsaBackend):
    def __init__(self, path, *, state, assembly_inputs):
        super().__init__(path, state=state, assembly_inputs=assembly_inputs)
        self._position_tuple = self._velocity_tuple = self._force_tuple = None
        self._position_array = self._velocity_array = self._force_array = None
        self._latest_assembly_force_tuple = self._latest_assembly_force_array = None

    def _dynamic_array(self, values, category):
        tuple_attr = f'_{category}_tuple'
        array_attr = f'_{category}_array'
        if values is getattr(self, tuple_attr):
            return getattr(self, array_attr)
        result = _vectors(values)
        if len(result) != 3 * self.count or not all(math.isfinite(x) for x in result):
            raise ValueError(f'Finite full {category} state required')
        return result

    def force(self, state, *, pressure, refresh=False):
        if len(state.positions) != self.count or state.masses != self.masses:
            raise ValueError('Fast backend bound to another mesh/mass state')
        if state.bulk_groups is not self.packed.groups:
            self.packed._pack(state.bulk_groups, self.count)
        p = self._dynamic_array(state.positions, 'position')
        v = self._dynamic_array(state.velocities, 'velocity')
        inputs = self.inputs
        feedback = feedback_prepare(state.positions, state.velocities, self.masses,
            self.geometry_y, layers=self.L, sections=self.S,
            target_x=inputs.get('target_x', 0.), target_z=inputs.get('target_z', 0.),
            patch_force=state.patch_force, width_parameter=state.width_parameter,
            plane_offset=state.plane_offset, _validated=True)
        selection = selection_descriptor(self.geometry_y, feedback.width_parameter)
        loads = (inputs.get('angular_speed', 0.), inputs.get('rotational_blend', 0.),
                 *feedback.patch_force, *inputs.get('selected_force', (0., 0., 0.)),
                 *inputs.get('selected_torque', (0., 0., 0.)))
        if len(loads) != 10 or not all(math.isfinite(x) for x in (
                *loads, pressure, inputs['outer_pressure'], state.plane_offset)):
            raise ValueError('Finite full external load settings required')
        out = (ct.c_double * (3 * self.count))()
        contacts = (ct.c_double * self.count)()
        reciprocals = (ct.c_double * 8)()
        packed = self.packed
        error = self.force_fn(self.N, self.L, self.S, p, v, self.mass_array,
            self.geometry_array, selection.radial_cutoff, selection.edge,
            selection.edge_fraction, _array(loads), len(packed.cells),
            packed.indices, packed.reference, packed.scales, packed.records,
            packed.maps, packed.ends, self.links, self.targets,
            self.anchor_array, self.plane_array, self.normal_array,
            state.plane_offset, pressure, inputs['outer_pressure'], int(refresh),
            out, contacts, reciprocals)
        if error:
            packed.groups = None
            raise ValueError(f'Fast ordered QSA force error {error}')
        groups = self._groups(state.bulk_groups, refresh)
        forces = _unpack(out, self.count)
        self._latest_assembly_force_tuple = forces
        self._latest_assembly_force_array = out
        assembly = ForceAssemblyResult(forces, tuple(contacts), feedback,
                                      selection, tuple(reciprocals), groups, {})
        return assembly, (p, v, out)

    def step(self, state, *, assembly_inputs, gas, step_factor, time_scale,
             auto_damping=False, goal_load=0., capture_stages=False):
        if capture_stages or not gas.fixed_pressure:
            raise ValueError('Fast backend requires fixed pressure and no stage snapshots')
        if assembly_inputs != self.inputs:
            raise ValueError('Fast backend assembly settings changed')
        if (type(state.step_counter) is not int or
                not 0 <= state.step_counter <= 0xffffffff or
                not all(math.isfinite(x) for x in
                        (step_factor, time_scale, state.ramp, state.damping)) or
                step_factor < 0 or time_scale < 0 or not 0 <= state.ramp <= 1):
            raise ValueError('Valid native timestep/controller state required')
        counter = (state.step_counter + 1) & 0xffffffff
        refresh = counter & 31 == 0
        old = self._dynamic_array(state.forces, 'force')
        assembly, arrays = self.force(state, pressure=gas.pressure_pa,
                                      refresh=refresh)
        p, v, force = arrays
        out_p = (ct.c_double * len(p))()
        out_v = (ct.c_double * len(p))()
        controls = (ct.c_double * 3)()
        error = self.relax_fn(self.count, p, v, old, force, self.mass_array,
            step_factor, time_scale, state.ramp, state.damping,
            int(auto_damping), out_p, out_v, controls)
        if error:
            raise ValueError(f'Fast QSA relaxation error {error}')
        measured = 0.
        for value in assembly.plane_magnitudes:
            measured = measured + value
        updated = replace(state, positions=_unpack(out_p, self.count),
            velocities=_unpack(out_v, self.count), forces=assembly.forces,
            bulk_groups=assembly.bulk_groups, ramp=controls[0],
            step_counter=counter, damping=controls[2],
            plane_offset=update_plane_load_control(state.plane_offset,
                                                    goal_load, measured),
            patch_force=assembly.feedback.patch_force,
            width_parameter=assembly.feedback.width_parameter)
        self._position_tuple, self._position_array = updated.positions, out_p
        self._velocity_tuple, self._velocity_array = updated.velocities, out_v
        self._force_tuple, self._force_array = updated.forces, force
        return StepResult(updated, state.forces, gas.pressure_pa, None,
                          controls[1], refresh, measured, assembly)

    def observe(self, state, *, assembly_inputs, gas):
        if not gas.fixed_pressure or assembly_inputs != self.inputs:
            raise ValueError('Fast getter requires its fixed-pressure bound inputs')
        assembly, _ = self.force(state, pressure=gas.pressure_pa)
        updated = replace(state, forces=assembly.forces,
            bulk_groups=assembly.bulk_groups,
            patch_force=assembly.feedback.patch_force,
            width_parameter=assembly.feedback.width_parameter)
        self._force_tuple = updated.forces
        self._force_array = self._latest_assembly_force_array
        return updated, gas.pressure_pa, assembly.plane_magnitudes
