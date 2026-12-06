"""Resident fixed-pressure QSA Case0–2 adapter for a prepared structural test."""

import ctypes as ct
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path

from .qsa_automated import AdaptiveHistory
from .qsa_convergence import CompletionMetric
from .qsa_initial_forces import selection_descriptor
from .qsa_native_inventory import matches_native_sources


DOUBLE_PTR = ct.POINTER(ct.c_double)
TRIPLE = ct.c_double * 3
SOURCE_DIR = Path(__file__).resolve().parents[1] / "tools/native"
SOURCE_NAMES = ("rf2_qsa_axisymmetric.c", "rf2_qsa_axisymmetric.h", "rf2_bulk_batch.c", "rf2_bulk.c")
# The original singleton standalone was built before prepared bulk cells.
# Both its original manifest (including its four source hashes) and DLL are pinned.
SINGLETON_STANDALONE_DLL = "d13a21beafaab77e21ee4bb44e03d72975bea430d89b5ae0b97d7e1469f37414"
SINGLETON_STANDALONE_MANIFEST = "4f1560918fb05f1f2898f56b3beac40e0de6307d13195f1074d20ab69b72f92e"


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
        "positions", "velocities", "forces", "contact", "cell_records", "previous_active"
    )] + [("counter", ct.c_uint32)] + [(name, ct.c_double) for name in (
        "ramp", "damping", "plane_offset", "effective_dt", "measured_load")]


class History(ct.Structure):
    _fields_ = [("counter", ct.c_uint32), ("stagnant_samples", ct.c_uint32),
                ("previous_mean", ct.c_double), ("previous_previous_mean", ct.c_double),
                ("reference_mean", ct.c_double)]


class Metric(ct.Structure):
    _fields_ = [(name, ct.c_double) for name in (
        "active_sum", "scaled_sum", "maximum", "mean", "error", "threshold", "progress"
    )] + [("completion_checked", ct.c_int), ("complete", ct.c_int)]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def array(values, ctype=ct.c_double):
    values = tuple(values)
    return (ctype * len(values))(*values)


def vectors(rows):
    return array(value for row in rows for value in row)


def selected_cell_locations(groups, nodes, layers, sections):
    by_endpoint = {cell.nodes[0]: (i, j) for i, group in enumerate(groups) for j, cell in enumerate(group)}
    return tuple(by_endpoint[(sector * layers + layer) * nodes + node]
                 for sector in (0, sections - 1) for layer in range(layers - 1) for node in range(nodes - 1))


def cell_records(cells):
    return array(value for cell in cells for record in cell.tetra_records for value in (
        *record.rotation, *(x for row in record.gradients for x in row),
        record.lambda_scaled, record.mu_scaled))


def _bind(path):
    path = Path(path).resolve(strict=True)
    individual = path.with_suffix(".build.json")
    manifest_path = individual if individual.exists() else path.with_name("manifest.json")
    manifest = json.loads(manifest_path.read_text())
    expected = manifest.get("output_sha256") or manifest.get("artifacts", {}).get(path.name)
    standalone_release = (manifest_path == individual and expected == SINGLETON_STANDALONE_DLL
                          and sha(individual) == SINGLETON_STANDALONE_MANIFEST)
    if expected != sha(path) or not (standalone_release or
            matches_native_sources(manifest.get("sources"), SOURCE_DIR, SOURCE_NAMES)):
        raise ValueError("Axisymmetric C source or DLL fingerprint mismatch")
    dll = ct.CDLL(str(path))
    for function in (dll.rf2_axisymmetric_step, dll.rf2_axisymmetric_refresh_forces):
        function.argtypes = [ct.POINTER(Mesh), ct.POINTER(Settings), ct.POINTER(State)]
        function.restype = ct.c_int
    dll.rf2_axisymmetric_advance.argtypes = [ct.POINTER(Mesh), ct.POINTER(Settings), ct.POINTER(State),
        ct.POINTER(History), ct.c_uint, ct.c_uint32, ct.c_double, ct.POINTER(Metric)]
    dll.rf2_axisymmetric_advance.restype = ct.c_int
    dll.rf2_axisymmetric_expand_display.argtypes = [ct.POINTER(Mesh), ct.POINTER(State), DOUBLE_PTR, DOUBLE_PTR]
    dll.rf2_axisymmetric_expand_display.restype = ct.c_int
    return dll


def _check_dynamic(state, contact, count):
    if (any(len(rows) != count or any(len(row) != 3 or not all(map(math.isfinite, row)) for row in rows)
            for rows in (state.positions, state.velocities, state.forces)) or
            len(contact) != count or not all(map(math.isfinite, contact)) or
            type(state.step_counter) is not int or not 0 <= state.step_counter <= 0xffffffff or
            not all(map(math.isfinite, (state.ramp, state.damping, state.plane_offset))) or
            not 0 <= state.ramp <= 1 or state.patch_force != (0., 0.) or state.width_parameter != -1.):
        raise ValueError("Invalid fixed-control axisymmetric state")


class NativeAxisymmetric:
    """Keep the active and inactive state resident across numerical blocks.

    The instance belongs to one structural test. Resume by preparing that
    test's immutable inputs and binding its saved state, contact and history.
    """

    def __init__(self, library, prepared, state, contact):
        self.library = _bind(library)
        inputs = prepared.assembly_inputs
        inner, outer = inputs["inner_geometry"], inputs["outer_geometry"]
        nodes, layers, sections = len(inner), inputs["layers"], inputs["sections"]
        self.count = nodes * layers * sections
        self.active = nodes * layers
        if (min(nodes, layers) < 2 or sections < 3 or self.count > (2**31 - 1) // 3 or len(outer) != nodes or
                not prepared.gas.fixed_pressure or inputs["target_x"] != 0. or inputs["target_z"] != 0. or
                inputs["reference_geometry"] or len(state.masses) != self.count or
                any(not math.isfinite(m) or m <= 0 for m in state.masses)):
            raise ValueError("Unsupported axisymmetric mesh or controls")
        _check_dynamic(state, contact, self.count)
        groups = state.bulk_groups
        self._locations = selected_cell_locations(groups, nodes, layers, sections)
        cells = tuple(groups[i][j] for i, j in self._locations)
        direction_node = (0, 1, 1, 1, 0, -1, -1, -1)
        link_rows = inputs["link_coefficients"]
        if (len(link_rows) != nodes or any(len(row) != 8 for row in link_rows) or
                any(row[k] is None for i, row in enumerate(link_rows) for k in (7, 0, 1, 2, 3, 4, 5)
                    if 0 <= i + direction_node[k] < nodes) or
                any(len(inputs[name]) != nodes for name in ("anchor_stiffness", "plane_stiffness")) or
                any(len(row) != 2 for row in (*inner, *outer)) or
                any(len(cell.nodes) != 8 or len(cell.reference_positions) != 8 or len(cell.tetra_records) != 10
                    for cell in cells)):
            raise ValueError("Unprepared axisymmetric topology")
        link_keys = [name for name, _ in Link._fields_]
        links = (Link * (nodes * 8))(*(Link(*(item[key] for key in link_keys)) if item is not None else Link()
                                      for row in link_rows for item in row))
        angle = 6.283185307179586 / sections
        self.mesh = Mesh(nodes, layers, sections, array(state.masses), vectors(inner), vectors(outer),
                         array(inputs["anchor_stiffness"]), array(inputs["plane_stiffness"]), links,
                         selection_descriptor((row[1] for row in outer), -1.0).radial_cutoff,
                         math.sin(angle), math.cos(angle), array((i for cell in cells for i in cell.nodes), ct.c_uint32),
                         vectors(row for cell in cells for row in cell.reference_positions),
                         array(cell.thermal_scale for cell in cells),
                         vectors(row for cell in cells for record in cell.tetra_records for row in record.geometry_map))
        self._settings = Settings(inputs["angular_speed"], prepared.gas.pressure_pa, inputs["outer_pressure"],
                                  TRIPLE(*inputs["plane_normal"]), TRIPLE(*inputs["selected_force"]),
                                  TRIPLE(*inputs["selected_torque"]), 0., 0., 1)
        self._template = state
        self._state = State(vectors(state.positions), vectors(state.velocities), vectors(state.forces),
                            array(contact), cell_records(cells), (ct.c_double * (3 * self.active))(),
                            state.step_counter, state.ramp, state.damping, state.plane_offset)
        angles = ((float(i) * 6.283185307179586) / float(sections) for i in range(sections))
        rotations = tuple((math.sin(a), math.cos(a)) for a in angles)
        self._display_sin = array(pair[0] for pair in rotations)
        self._display_cos = array(pair[1] for pair in rotations)
        self.completion_checked = False
        self._failed = False

    def _invoke(self, function, *args):
        if self._failed:
            raise RuntimeError("Axisymmetric C state invalidated by an earlier error")
        status = function(*args)
        if status:
            self._failed = True
            raise ValueError(f"Axisymmetric C operation failed ({status})")

    def refresh(self):
        self._invoke(self.library.rf2_axisymmetric_refresh_forces, ct.byref(self.mesh),
                     ct.byref(self._settings), ct.byref(self._state))

    def advance(self, history, steps, *, step_factor, time_scale, total_mass):
        local_steps = (self._state.counter + 1) & 0xffffffff
        if (type(steps) is not int or not 1 <= steps <= 1000 - local_steps % 1000 or
                not all(map(math.isfinite, (step_factor, time_scale, total_mass))) or
                min(step_factor, time_scale, total_mass) < 0 or
                any(type(n) is not int or not 0 <= n <= 0xffffffff for n in (history.counter, history.stagnant_samples))):
            raise ValueError("Invalid axisymmetric C advance request or boundary")
        self._settings.step_factor, self._settings.time_scale = step_factor, time_scale
        c_history = History(history.counter, history.stagnant_samples, history.previous_mean,
                            history.previous_previous_mean, history.reference_mean)
        metric = Metric()
        self._invoke(self.library.rf2_axisymmetric_advance, ct.byref(self.mesh), ct.byref(self._settings),
                     ct.byref(self._state), ct.byref(c_history), steps,
                     round(max(0., 1. - step_factor) * 1000.), total_mass, ct.byref(metric))
        self.completion_checked = bool(metric.completion_checked)
        return (AdaptiveHistory(c_history.counter, c_history.previous_mean, c_history.previous_previous_mean,
                                c_history.reference_mean, c_history.stagnant_samples),
                CompletionMetric(metric.active_sum, metric.scaled_sum, metric.maximum, metric.mean, metric.error,
                                 metric.threshold, metric.progress, metric.error <= metric.threshold, self.count, True))

    def apply_display(self, counter):
        if type(counter) is not int or not 0 <= counter <= 0xffffffff:
            raise ValueError("Unsigned 32-bit display counter required")
        counter = (counter + 1) & 0xffffffff
        if counter & 7:
            return counter, False
        self._invoke(self.library.rf2_axisymmetric_expand_display, ct.byref(self.mesh), ct.byref(self._state),
                     self._display_sin, self._display_cos)
        return counter, True

    def replace_motion(self, positions, velocities):
        """Import only geometry and velocity after an external display update."""
        if self._failed:
            raise RuntimeError("Axisymmetric C state invalidated by an earlier error")
        for rows in (positions, velocities):
            if len(rows) != self.count or any(len(row) != 3 or not all(map(math.isfinite, row)) for row in rows):
                raise ValueError("Invalid display motion")
        for pointer, rows in ((self._state.positions, positions), (self._state.velocities, velocities)):
            data = vectors(rows)
            ct.memmove(pointer, data, ct.sizeof(data))

    def get_state(self):
        if self._failed:
            raise RuntimeError("Axisymmetric C state invalidated by an earlier error")
        native = self._state
        groups = [list(group) for group in self._template.bulk_groups]
        for selected, (i, j) in enumerate(self._locations):
            cell = groups[i][j]
            records = []
            for t, record in enumerate(cell.tetra_records):
                offset = 230 * selected + 23 * t
                records.append(replace(record, rotation=tuple(native.cell_records[offset:offset + 9])))
            groups[i][j] = replace(cell, tetra_records=tuple(records))

        def unfold(pointer):
            values = iter(pointer[:3 * self.count])
            return tuple(zip(values, values, values))

        state = replace(self._template, positions=unfold(native.positions), velocities=unfold(native.velocities),
                        forces=unfold(native.forces), bulk_groups=tuple(map(tuple, groups)),
                        step_counter=native.counter, ramp=native.ramp, damping=native.damping,
                        plane_offset=native.plane_offset)
        return state, tuple(native.contact[:self.count])
