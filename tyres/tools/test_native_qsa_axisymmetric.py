"""Bitwise comparison of the C Case0–2 arithmetic with the Sport225 source."""

import ctypes as ct
from dataclasses import replace
import math
import os
from pathlib import Path
import unittest

from tyres.reconstruction.native_axisymmetric import NativeAxisymmetric
from tyres.reconstruction.qsa_automated import (
    AdaptiveHistory, adaptive_update, prepare_structural_test, structural_settings,
)
from tyres.reconstruction.qsa_axisymmetric import assemble_axisymmetric, axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_display import update_axisymmetric_display
from tyres.reconstruction.qsa_initial_forces import selection_descriptor
from tyres.reconstruction.tgm_input import load_tgm


DOUBLE_PTR = ct.POINTER(ct.c_double)
TRIPLE = ct.c_double * 3
TGM = (Path(__file__).resolve().parents[2] / "tyres/scenarios/qsa_matrix_validation" /
       "sport225_onepoint_legacy.tgm")


class Link(ct.Structure):
    _fields_ = [(name, ct.c_double) for name in (
        "rest_length", "tension_stiffness", "compression_stiffness", "tension_fraction",
        "compression_fraction", "blend", "damping")] + [("bypass_transition", ct.c_int)]


class Mesh(ct.Structure):
    _fields_ = [(name, ct.c_int) for name in ("profile_count", "layers", "sections")] + [
        (name, DOUBLE_PTR) for name in ("masses", "inner", "outer", "anchor_stiffness", "plane_stiffness")
    ] + [("links", ct.POINTER(Link)), ("radial_cutoff", ct.c_double),
         ("neighbor_sine", ct.c_double), ("neighbor_cosine", ct.c_double),
         ("cell_indices", ct.POINTER(ct.c_uint32)), ("cell_reference", DOUBLE_PTR),
         ("cell_scales", DOUBLE_PTR), ("cell_maps", DOUBLE_PTR)]


class Settings(ct.Structure):
    _fields_ = [("angular_speed", ct.c_double), ("inner_pressure", ct.c_double),
                ("outer_pressure", ct.c_double), ("normal", TRIPLE),
                ("selected_force", TRIPLE), ("selected_torque", TRIPLE),
                ("step_factor", ct.c_double), ("time_scale", ct.c_double),
                ("auto_damping", ct.c_int)]


class State(ct.Structure):
    _fields_ = [(name, DOUBLE_PTR) for name in (
        "positions", "velocities", "forces", "contact", "cell_records", "previous_active")
    ] + [("counter", ct.c_uint32)] + [(name, ct.c_double) for name in (
        "ramp", "damping", "plane_offset", "effective_dt", "measured_load")]


class History(ct.Structure):
    _fields_ = [("counter", ct.c_uint32), ("stagnant_samples", ct.c_uint32),
                ("previous_mean", ct.c_double), ("previous_previous_mean", ct.c_double),
                ("reference_mean", ct.c_double)]


class Metric(ct.Structure):
    _fields_ = [(name, ct.c_double) for name in (
        "active_sum", "scaled_sum", "maximum", "mean", "error", "threshold", "progress"
    )] + [("completion_checked", ct.c_int), ("complete", ct.c_int)]


def array(values, ctype=ct.c_double):
    values = tuple(values)
    return (ctype * len(values))(*values)


def vectors(rows):
    return array(value for row in rows for value in row)


def selected_cells(groups, nodes, layers, sections):
    by_endpoint = {cell.nodes[0]: cell for group in groups for cell in group}
    return [by_endpoint[(sector * layers + layer) * nodes + node]
            for sector in (0, sections - 1) for layer in range(layers - 1) for node in range(nodes - 1)]


def cell_records(cells):
    return array(value for cell in cells for record in cell.tetra_records for value in (
        *record.rotation, *(x for row in record.gradients for x in row),
        record.lambda_scaled, record.mu_scaled))


def bind_native(library):
    lib = ct.CDLL(library)
    for function in (lib.rf2_axisymmetric_step, lib.rf2_axisymmetric_refresh_forces):
        function.argtypes = [ct.POINTER(Mesh), ct.POINTER(Settings), ct.POINTER(State)]
        function.restype = ct.c_int
    lib.rf2_axisymmetric_advance.argtypes = [ct.POINTER(Mesh), ct.POINTER(Settings), ct.POINTER(State),
        ct.POINTER(History), ct.c_uint, ct.c_uint32, ct.c_double, ct.POINTER(Metric)]
    lib.rf2_axisymmetric_advance.restype = ct.c_int
    return lib


def pack(prepared, controls):
    inputs = prepared.assembly_inputs
    state = prepared.state
    inner, outer = inputs["inner_geometry"], inputs["outer_geometry"]
    nodes, layers, sections = len(inner), inputs["layers"], inputs["sections"]
    cells = selected_cells(state.bulk_groups, nodes, layers, sections)
    angle = 6.283185307179586 / sections
    link_keys = [name for name, _ in Link._fields_]
    links = (Link * (nodes * 8))(*(Link(*(item[key] for key in link_keys)) if item is not None else Link()
                                  for row in inputs["link_coefficients"] for item in row))
    mesh = Mesh(nodes, layers, sections, array(state.masses), vectors(inner), vectors(outer),
                array(inputs["anchor_stiffness"]), array(inputs["plane_stiffness"]), links,
                selection_descriptor((row[1] for row in outer), -1.0).radial_cutoff,
                math.sin(angle), math.cos(angle), array((i for cell in cells for i in cell.nodes), ct.c_uint32),
                vectors(row for cell in cells for row in cell.reference_positions),
                array(cell.thermal_scale for cell in cells),
                vectors(row for cell in cells for record in cell.tetra_records for row in record.geometry_map))
    settings = Settings(inputs["angular_speed"], prepared.gas.pressure_pa, inputs["outer_pressure"],
                        TRIPLE(*inputs["plane_normal"]), TRIPLE(*inputs["selected_force"]),
                        TRIPLE(*inputs["selected_torque"]), controls["step_factor"], controls["time_scale_s"], 1)
    native = State(vectors(state.positions), vectors(state.velocities), vectors(state.forces),
                   array(prepared.plane_magnitudes), cell_records(cells), (ct.c_double * (3 * nodes * layers))(),
                   state.step_counter, state.ramp, state.damping, state.plane_offset)
    return mesh, settings, native


class NativeAxisymmetricTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        library = os.environ.get("RF2_AXISYMMETRIC_LIBRARY")
        if not library or not TGM.is_file():
            raise unittest.SkipTest("RF2_AXISYMMETRIC_LIBRARY or Sport225 TGM missing")
        cls.lib = bind_native(library)
        cls.path = library
        cls.model = load_tgm(TGM).require_valid()
        cls.base = dict(anchor_stiffness="source_ring_and_rim", plane_stiffness="source_tread",
                        gas=dict(fixed_pressure=True, pressure_pa=335425., moles=1., temperature_k=353.15,
                                 rim_volume=0.01817), compression_fraction=-0.002,
                        tension_fraction=0.0001, transition_blend=0.5, rotational_blend=0.,
                        ramp=1., damping=0.99, time_scale_s=7e-7, step_factor=1.)
        controls, axisymmetric = structural_settings(cls.base, test_index=0, total_mass=10.,
                                                       gauge_pressure=234100., temperature=353.15,
                                                       rotation_squared=0.)
        cls.prepared = prepare_structural_test(cls.model, controls, axisymmetric=axisymmetric)
        cls.mass = native_total_mass(cls.prepared.state.masses)

    def assert_buffer(self, ptr, values):
        expected = bytes(values)
        self.assertEqual(ct.string_at(ptr, len(expected)), expected)

    def check_case(self, index, rotation_squared, count):
        controls, symmetry = structural_settings(self.base, test_index=index, total_mass=self.mass,
                                                  gauge_pressure=234100., temperature=353.15,
                                                  rotation_squared=rotation_squared)
        self.assertTrue(symmetry)
        # TGM mesh preparation depends on temperature, not these explicit
        # structural excitations. Each comparison starts from zero histories.
        inputs = {**self.prepared.assembly_inputs, "selected_force": tuple(controls["selected_force"]),
                  "selected_torque": tuple(controls["selected_torque"]),
                  "angular_speed": controls["angular_speed_rad_s"]}
        fixture = replace(self.prepared, assembly_inputs=inputs)
        source, contact = fixture.state, fixture.plane_magnitudes
        mesh, settings, native = pack(fixture, controls)
        inputs["bulk_topology"] = AxisymmetricBulkTopology.prepare(source.bulk_groups, len(source.positions))
        # Verify the two force-only preflight calls independently.
        for _ in range(2):
            oracle = assemble_axisymmetric(source.positions, source.velocities, source.masses,
                bulk_groups=source.bulk_groups, plane_offset=source.plane_offset,
                patch_force=source.patch_force, width_parameter=source.width_parameter,
                inner_pressure=fixture.gas.pressure_pa, refresh_rotations=False, capture_stages=False,
                existing_forces=source.forces, existing_plane_magnitudes=contact, **inputs)
            source = replace(source, forces=oracle.forces, bulk_groups=oracle.bulk_groups)
            contact = oracle.plane_magnitudes
            self.assertEqual(self.lib.rf2_axisymmetric_refresh_forces(ct.byref(mesh), ct.byref(settings), ct.byref(native)), 0)
            self.assertEqual(native.counter, source.step_counter)
            self.assert_buffer(native.forces, vectors(source.forces))
            self.assert_buffer(native.contact, array(contact))
        for step in range(count):
            oracle = axisymmetric_step(source, assembly_inputs=inputs, gas=fixture.gas,
                                        step_factor=controls["step_factor"], time_scale=controls["time_scale_s"],
                                        previous_plane_magnitudes=contact, auto_damping=True,
                                        capture_stages=False, _validated=True)
            source, contact = oracle.state, oracle.assembly.plane_magnitudes
            self.assertEqual(self.lib.rf2_axisymmetric_step(ct.byref(mesh), ct.byref(settings), ct.byref(native)), 0)
            if step not in (0, 3, 31, 32, count - 1):
                continue
            with self.subTest(case=index, step=step):
                self.assertEqual(native.counter, source.step_counter)
                self.assertEqual(bytes(TRIPLE(native.ramp, native.damping, native.effective_dt)),
                                 bytes(TRIPLE(source.ramp, source.damping, oracle.effective_dt)))
                self.assertEqual(native.measured_load, oracle.measured_contact_load)
                self.assert_buffer(native.positions, vectors(source.positions))
                self.assert_buffer(native.velocities, vectors(source.velocities))
                self.assert_buffer(native.forces, vectors(source.forces))
                self.assert_buffer(native.contact, array(contact))
                self.assert_buffer(native.previous_active, vectors(oracle.previous_forces))
                self.assert_buffer(native.cell_records, cell_records(selected_cells(
                    source.bulk_groups, mesh.profile_count, mesh.layers, mesh.sections)))

    def test_sport225_core(self):
        self.check_case(0, 0., 33)
        self.check_case(1, 0., 4)
        self.check_case(2, 20400., 4)

    def test_native_block_carries_adaptive_history(self):
        controls, _ = structural_settings(self.base, test_index=1, total_mass=self.mass,
                                          gauge_pressure=234100., temperature=353.15,
                                          rotation_squared=0.)
        inputs = {**self.prepared.assembly_inputs, "selected_force": tuple(controls["selected_force"])}
        # A resumed display can leave the largest speed and nonzero loads in
        # sectors that stay untouched until the next display expansion.
        inactive = len(self.prepared.state.positions) // 2
        velocities = list(self.prepared.state.velocities)
        velocities[inactive] = (2.0, -0.5, 0.1)
        magnitudes = list(self.prepared.plane_magnitudes)
        magnitudes[inactive:inactive+2] = (0.25, -0.0)
        source = replace(self.prepared.state, velocities=tuple(velocities), step_counter=964, ramp=0.76)
        fixture = replace(self.prepared, state=source, assembly_inputs=inputs, plane_magnitudes=tuple(magnitudes))
        contact = fixture.plane_magnitudes
        mesh, settings, native = pack(fixture, controls)
        inputs["bulk_topology"] = AxisymmetricBulkTopology.prepare(source.bulk_groups, len(source.positions))
        history = AdaptiveHistory(0xfffffff9, 0., 0., 0., 0)
        c_history, c_metric = History(history.counter, 0, 0., 0., 0.), Metric()
        active = mesh.profile_count * mesh.layers
        for chunk in (34, 1):
            self.assertEqual(self.lib.rf2_axisymmetric_advance(ct.byref(mesh), ct.byref(settings),
                ct.byref(native), ct.byref(c_history), chunk, 0, self.mass, ct.byref(c_metric)), 0)
            for _ in range(chunk):
                oracle = axisymmetric_step(source, assembly_inputs=inputs, gas=fixture.gas,
                    step_factor=controls["step_factor"], time_scale=controls["time_scale_s"],
                    previous_plane_magnitudes=contact, auto_damping=True, capture_stages=False, _validated=True)
                source, contact = oracle.state, oracle.assembly.plane_magnitudes
                metric = completion_metric(source.forces[:active], total_mass=self.mass,
                                           full_state_count=len(source.positions), section_count=mesh.sections,
                                           axisymmetric=True)
                adaptation = adaptive_update(history, mean_force=metric.mean_force_norm, ramp=source.ramp,
                                             user_dt_multiplier=controls["step_factor"], round_to_int=round)
                history = adaptation.history
                source = replace(source, ramp=adaptation.ramp)
            self.assertEqual(native.counter, source.step_counter)
            self.assertEqual(native.ramp, source.ramp)
            self.assertEqual(native.measured_load, oracle.measured_contact_load)
            self.assert_buffer(native.positions, vectors(source.positions))
            self.assert_buffer(native.velocities, vectors(source.velocities))
            self.assert_buffer(native.forces, vectors(source.forces))
            self.assert_buffer(native.contact, array(contact))
            self.assertEqual(bytes(c_history), bytes(History(history.counter, history.stagnant_samples,
                history.previous_mean, history.previous_previous_mean, history.reference_mean)))
            checked = (source.step_counter + 1) % 1000 == 0
            self.assertEqual(bytes(c_metric), bytes(Metric(metric.active_force_sum, metric.scaled_force_sum,
                metric.maximum_force_norm, metric.mean_force_norm, metric.combined_error, metric.threshold,
                metric.progress_percent, checked, checked and metric.complete)))

    def test_adapter_export_resume_and_display(self):
        fixture = self.prepared
        initial = AdaptiveHistory(0, 0., 0., 0., 0)
        settings = dict(step_factor=1., time_scale=7e-7, total_mass=self.mass)
        direct = NativeAxisymmetric(self.path, fixture, fixture.state, fixture.plane_magnitudes)
        serial = NativeAxisymmetric(self.path, fixture, fixture.state, fixture.plane_magnitudes)
        for runner in (direct, serial):
            runner.refresh()
            runner.refresh()
        full_history, full_metric = direct.advance(initial, 33, **settings)
        history, _ = serial.advance(initial, 32, **settings)
        state, contact = serial.get_state()
        resumed = NativeAxisymmetric(self.path, fixture, state, contact)
        history, metric = resumed.advance(history, 1, **settings)
        self.assertEqual((history, metric), (full_history, full_metric))
        state, contact = resumed.get_state()
        full_state, full_contact = direct.get_state()
        for field in ("positions", "velocities", "forces"):
            self.assertEqual(bytes(vectors(getattr(state, field))), bytes(vectors(getattr(full_state, field))))
        self.assertEqual(bytes(array(contact)), bytes(array(full_contact)))
        self.assertEqual(state.bulk_groups, full_state.bulk_groups)
        display = update_axisymmetric_display(state, symmetric=True, counter=7, profile_count=49,
                                              layer_count=2, section_count=122)
        counter, expanded = resumed.apply_display(7)
        self.assertEqual((counter, expanded), (display.counter, display.expanded))
        updated, _ = resumed.get_state()
        self.assertEqual(bytes(vectors(updated.positions)), bytes(vectors(display.state.positions)))
        self.assertEqual(bytes(vectors(updated.velocities)), bytes(vectors(display.state.velocities)))
        direct.replace_motion(display.state.positions, display.state.velocities)
        replaced, _ = direct.get_state()
        self.assertEqual(bytes(vectors(replaced.positions)), bytes(vectors(updated.positions)))
        self.assertEqual(bytes(vectors(replaced.velocities)), bytes(vectors(updated.velocities)))


if __name__ == "__main__":
    unittest.main()
