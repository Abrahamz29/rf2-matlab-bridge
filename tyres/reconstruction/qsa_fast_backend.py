"""Optional fixed-pressure full-mesh backend, with ordinary checkpoint states.

Existing solvers and their source hashes remain unchanged. Bulk packing uses
the established immutable-group wrapper; all refreshed rotations are returned
to the caller, so no numerical history exists only inside this object.
"""
from __future__ import annotations

import ctypes as ct
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
from .qsa_native_inventory import matches_native_sources

from .qsa_feedback import feedback_prepare
from .qsa_force_assembly_batched import ForceAssemblyResult
from .qsa_initial_forces import _inputs, selection_descriptor
from .qsa_native_crt_trig import sin_cos
from .qsa_relaxation import update_plane_load_control
from .qsa_step_batched import StepResult


def _array(values):
    values = tuple(values)
    return (ct.c_double * len(values))(*values)


def _vectors(values):
    return _array(x for row in values for x in row)


def _unpack(values, count):
    return tuple(tuple(values[3 * i + c] for c in range(3)) for i in range(count))


class FastQsaBackend:
    def __init__(self, path, *, state, assembly_inputs):
        path = Path(path).resolve()
        report = json.loads(path.with_suffix('.build.json').read_text())
        source = Path(__file__).resolve().parents[1] / 'tools/native'
        names = {'rf2_qsa_fast.c', 'rf2_bulk_batch.c', 'rf2_bulk.c', 'rf2_qsa_stages.c'}
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        if set(report['sources']) != names or digest(path) != report['output_sha256']:
            raise ValueError('Fast QSA binary/source inventory mismatch')
        if not matches_native_sources(report['sources'], source, names):
            raise ValueError('Fast QSA source changed; rebuild required')
        self.library = ct.CDLL(str(path))
        self.build_report = report
        double_p = ct.POINTER(ct.c_double)
        uint_p = ct.POINTER(ct.c_uint32)
        self.force_fn = self.library.rf2_qsa_fast_force
        self.force_fn.argtypes = [ct.c_int] * 3 + [double_p] * 4 + [
            ct.c_double, ct.c_uint32, ct.c_double, double_p, ct.c_uint32,
            uint_p, double_p, double_p, double_p, double_p, uint_p,
            double_p, double_p, double_p, double_p, double_p,
            ct.c_double, ct.c_double, ct.c_double, ct.c_int,
            double_p, double_p, double_p]
        self.force_fn.restype = ct.c_int
        self.relax_fn = self.library.rf2_qsa_fast_relax
        self.relax_fn.argtypes = [ct.c_int] + [double_p] * 5 + [
            ct.c_double] * 4 + [ct.c_int] + [double_p] * 3
        self.relax_fn.restype = ct.c_int
        inputs = dict(assembly_inputs)
        if inputs.get('reference_geometry', False):
            raise ValueError('Fast backend currently supports current-coordinate loads only')
        self.N = len(inputs['outer_geometry'])
        self.L, self.S = inputs['layers'], inputs['sections']
        if self.N < 2 or self.L < 2 or self.S < 4 or self.S % 2:
            raise ValueError('Full even-section boundary mesh required')
        if not len(inputs['inner_geometry']) == self.N:
            raise ValueError('Matching inner/outer profile required')
        p, m, g = _inputs(state.positions, state.masses,
                           [row[1] for row in inputs['outer_geometry']], self.L, self.S)
        _inputs(state.velocities, m, g, self.L, self.S)
        if any(mass <= 0 for mass in m):
            raise ValueError('Positive node masses required')
        self.count, self.masses, self.geometry_y = len(p), m, g
        self.mass_array, self.geometry_array = _array(m), _array(g)
        self.packed = inputs['bulk_batch_kernel']
        self.packed._pack(state.bulk_groups, self.count)
        # Validate full native color/insertion order once before trusting it.
        from .qsa_initialization import bulk_cells
        expected = [[] for _ in range(8)]
        for nodes in bulk_cells(profile_count=self.N, layer_count=self.L,
                                section_count=self.S):
            start = nodes[0]
            color = (start % self.N & 1) + 2 * ((start // self.N) % self.L & 1) + \
                    4 * (start // (self.L * self.N) & 1)
            expected[color].append(nodes)
        if any(tuple(cell.nodes for cell in group) != tuple(wanted)
               for group, wanted in zip(state.bulk_groups, expected, strict=True)):
            raise ValueError('Complete ordered native bulk groups required')
        link_names = ('rest_length', 'tension_stiffness', 'compression_stiffness',
                      'tension_fraction', 'compression_fraction', 'blend',
                      'bypass_transition', 'damping')
        flat = []
        if len(inputs['link_coefficients']) != self.N:
            raise ValueError('Link profile count mismatch')
        for node, row in enumerate(inputs['link_coefficients']):
            if len(row) != 4:
                raise ValueError('Four link slots per profile required')
            for slot, coeff in enumerate(row):
                if node == self.N - 1 and slot:
                    flat.extend((0.,) * 8)
                    continue
                if coeff is None or set(coeff) - set(link_names):
                    raise ValueError('Complete known link coefficients required')
                values = dict(tension_fraction=0., compression_fraction=0.,
                              blend=.5, bypass_transition=False, damping=0.)
                values.update(coeff)
                row_values = [float(values[name]) for name in link_names]
                if (not all(math.isfinite(x) for x in row_values) or
                        row_values[0] <= 0 or min(row_values[1], row_values[2], row_values[7]) < 0 or
                        row_values[3] < 0 or row_values[4] > 0):
                    raise ValueError('Valid prepared link coefficient domains required')
                row_values[6] = float(bool(values['bypass_transition']))
                flat.extend(row_values)
        self.links = _array(flat)
        self.anchor = tuple(inputs['anchor_stiffness'])
        self.plane = tuple(inputs['plane_stiffness'])
        self.normal = tuple(inputs['plane_normal'])
        if len(self.anchor) != self.N or len(self.plane) != self.N or len(self.normal) != 3:
            raise ValueError('Boundary profile dimensions differ')
        if any(value < 0 for value in (*self.anchor, *self.plane)):
            raise ValueError('Nonnegative anchor/plane stiffness required')
        targets = []
        for section in range(self.S):
            sine, cosine = sin_cos((section * 6.283185307179586) / self.S)
            for layer in range(self.L):
                fraction = layer / (self.L - 1)
                for inner, outer in zip(inputs['inner_geometry'], inputs['outer_geometry']):
                    x = (outer[0] - inner[0]) * fraction + inner[0]
                    radius = (outer[1] - inner[1]) * fraction + inner[1]
                    targets.extend((x, radius * cosine, radius * sine))
        if not all(math.isfinite(x) for seq in (
                flat, targets, self.anchor, self.plane, self.normal, g) for x in seq):
            raise ValueError('Finite static QSA inputs required')
        self.targets = _array(targets)
        self.anchor_array, self.plane_array, self.normal_array = \
            _array(self.anchor), _array(self.plane), _array(self.normal)
        self.inputs = inputs

    def _groups(self, groups, refresh):
        if not refresh:
            return groups
        cursor = 0
        updated = []
        for group in groups:
            next_group = []
            for cell in group:
                records = []
                for tetra, record in enumerate(cell.tetra_records):
                    offset = cursor * 230 + tetra * 23
                    records.append(replace(record, rotation=tuple(
                        self.packed.records[offset + j] for j in range(9))))
                next_group.append(replace(cell, tetra_records=tuple(records)))
                cursor += 1
            updated.append(tuple(next_group))
        result = tuple(updated)
        self.packed.groups = result
        return result

    def force(self, state, *, pressure, refresh=False):
        if len(state.positions) != self.count or state.masses != self.masses:
            raise ValueError('Fast backend bound to another mesh/mass state')
        if state.bulk_groups is not self.packed.groups:
            self.packed._pack(state.bulk_groups, self.count)
        p, v = _vectors(state.positions), _vectors(state.velocities)
        if len(p) != 3 * self.count or len(v) != len(p) or \
                not all(math.isfinite(x) for values in (p, v) for x in values):
            raise ValueError('Finite full position/velocity state required')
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
        out, contacts, reciprocals = (ct.c_double * (3 * self.count))(), \
            (ct.c_double * self.count)(), (ct.c_double * 8)()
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
        assembly = ForceAssemblyResult(_unpack(out, self.count), tuple(contacts),
                    feedback, selection, tuple(reciprocals), groups, {})
        return assembly, (p, v, out)

    def step(self, state, *, assembly_inputs, gas, step_factor, time_scale,
             auto_damping=False, goal_load=0., capture_stages=False):
        if capture_stages or not gas.fixed_pressure:
            raise ValueError('Fast backend requires fixed pressure and no stage snapshots')
        if assembly_inputs != self.inputs:
            raise ValueError('Fast backend assembly settings changed')
        if (type(state.step_counter) is not int or not 0 <= state.step_counter <= 0xffffffff or
                not all(math.isfinite(x) for x in (step_factor, time_scale, state.ramp, state.damping)) or
                step_factor < 0 or time_scale < 0 or not 0 <= state.ramp <= 1):
            raise ValueError('Valid native timestep/controller state required')
        counter = (state.step_counter + 1) & 0xffffffff
        refresh = counter & 31 == 0
        assembly, arrays = self.force(state, pressure=gas.pressure_pa, refresh=refresh)
        p, v, force = arrays
        old = _vectors(state.forces)
        if len(old) != len(p) or not all(math.isfinite(x) for x in old):
            raise ValueError('Finite full previous-force state required')
        out_p, out_v, controls = (ct.c_double * len(p))(), \
            (ct.c_double * len(p))(), (ct.c_double * 3)()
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
                    plane_offset=update_plane_load_control(state.plane_offset, goal_load, measured),
                    patch_force=assembly.feedback.patch_force,
                    width_parameter=assembly.feedback.width_parameter)
        return StepResult(updated, state.forces, gas.pressure_pa, None,
                          controls[1], refresh, measured, assembly)

    def observe(self, state, *, assembly_inputs, gas):
        if not gas.fixed_pressure or assembly_inputs != self.inputs:
            raise ValueError('Fast getter requires its fixed-pressure bound inputs')
        assembly, _ = self.force(state, pressure=gas.pressure_pa)
        return replace(state, forces=assembly.forces, bulk_groups=assembly.bulk_groups,
                       patch_force=assembly.feedback.patch_force,
                       width_parameter=assembly.feedback.width_parameter), \
               gas.pressure_pa, assembly.plane_magnitudes
