"""Native QSA timestep search on persistent, TGM-specific force and rotation buffers."""
import ctypes as ct
from dataclasses import asdict, dataclass
import math
from time import monotonic

import numpy as np

from tyres.reconstruction.qsa_calibration import calibrate
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_initial_forces import selection_descriptor
from tyres.tools.tyre_build_backend import NATIVE, source_calibration
from tyres.tools.tyre_build_structure_mesh import (
    PackedMesh, UnsupportedMeshMaterial, fixed_source_template, supports_native_layout, supports_source,
)


_DOUBLE = ct.POINTER(ct.c_double)


def _ptr(array):
    return array.ctypes.data_as(_DOUBLE)


@dataclass
class TrialState:
    positions: np.ndarray
    velocities: np.ndarray
    forces: np.ndarray
    counter: int


class CalibrationMesh:
    def __init__(self, library, model, base, current):
        settings = {**base, **{k: current[k] for k in ("carcass_temperature_k", "angular_speed_rad_s",
            "plane_normal", "plane_offset")}, "gas": {**base["gas"], "fixed_pressure": current["fixed_pressure"],
                                                      "pressure_pa": current["pressure_pa"]}}

        def bulk(model, positions, **layout):
            self.packed = PackedMesh(library, model, positions, **layout, materialize=False)
            return self.packed.groups, self.packed.pairs

        prepared = fixed_source_template(model, settings, bulk=bulk, axisymmetric=False)
        inputs = {**prepared.assembly_inputs, "bulk_batch_kernel": self.packed}
        self.fast = FastQsaBackend(NATIVE / "rf2_qsa_fast.dll", state=prepared.state, assembly_inputs=inputs)
        initial, _, _ = self.fast.observe(prepared.state, assembly_inputs=inputs, gas=prepared.gas)
        self.positions = np.ascontiguousarray(initial.positions, dtype=np.float64)
        self.original_records = bytes(self.packed.records)
        # Admitted zero X/Z targets retain both zero patch loads and a constant
        # width under every dynamic position. The full initial getter ran above.
        self.selection = selection_descriptor(self.fast.geometry_y, initial.width_parameter)
        self.loads = np.array([current["angular_speed_rad_s"], base["rotational_blend"], *initial.patch_force,
                              *base["selected_force"], *base["selected_torque"]], dtype=np.float64)
        self.contacts = np.empty(self.fast.count)
        self.reciprocals = np.empty(8)
        self.outer_pressure = base["outer_pressure_pa"]
        self.step_factor = base["step_factor"]

    def reset(self):
        ct.memmove(self.packed.records, self.original_records, len(self.original_records))
        return TrialState(self.positions, np.zeros_like(self.positions), np.zeros_like(self.positions), 0xffffffff)

    def force(self, state, current, refresh):
        fast, packed, selection = self.fast, self.packed, self.selection
        out = np.empty_like(state.positions)
        code = fast.force_fn(fast.N, fast.L, fast.S, _ptr(state.positions), _ptr(state.velocities),
            fast.mass_array, fast.geometry_array, selection.radial_cutoff, selection.edge, selection.edge_fraction,
            _ptr(self.loads), len(packed.cells), packed.indices, packed.reference, packed.scales, packed.records,
            packed.maps, packed.ends, fast.links, fast.targets, fast.anchor_array, fast.plane_array, fast.normal_array,
            current["plane_offset"], current["pressure_pa"], self.outer_pressure, int(refresh),
            _ptr(out), _ptr(self.contacts), _ptr(self.reciprocals))
        if code or not np.isfinite(out).all():
            raise ValueError(f"Native source calibration force failed, status {code}")
        return out

    def advance(self, state, current):
        counter = (state.counter+1) & 0xffffffff
        force = self.force(state, current, counter % 32 == 0)
        positions, velocities, control = np.empty_like(state.positions), np.empty_like(state.positions), np.empty(3)
        code = self.fast.relax_fn(self.fast.count, _ptr(state.positions), _ptr(state.velocities), _ptr(state.forces),
            _ptr(force), self.fast.mass_array, self.step_factor, current["time_scale_s"], current["ramp"],
            current["damping"], 1, _ptr(positions), _ptr(velocities), _ptr(control))
        if code or not all(np.isfinite(a).all() for a in (positions, velocities, control)):
            raise ValueError(f"Native source calibration advance failed, status {code}")
        return TrialState(positions, velocities, force, counter), {
            **current, "ramp": float(control[0]), "damping": float(control[2])}


def source_mesh_calibration(library, model, base, *, observe_frame=None):
    if not supports_native_layout(model) or not supports_source(base) or base["goal_load_n"] > 0:
        return source_calibration(model, base)
    started = monotonic()
    meshes = {}
    active = None

    def record(phase, state, controls):
        if observe_frame is not None:
            observe_frame(phase, state, controls, active.packed.records)

    def prepare(current):
        nonlocal active
        key = (current["carcass_temperature_k"], current["angular_speed_rad_s"], tuple(current["plane_normal"]),
               current["plane_offset"], current["fixed_pressure"], current["pressure_pa"])
        if key not in meshes:
            meshes[key] = CalibrationMesh(library, model, base, current)
        active = meshes[key]
        state = active.reset()
        record("prepare", state, current)
        return state

    def evaluate(state, current, *, recalculate):
        if recalculate:
            state.forces = active.force(state, current, False)
        record("observe", state, current)
        x, y, z = state.forces.T
        norms = np.sqrt((x*x + y*y) + z*z)
        # force_residual accumulates in order. NumPy's sum can use a pairwise tree.
        return state, float(np.add.accumulate(norms)[-1])

    def advance(state, current):
        state, current = active.advance(state, current)
        record("advance", state, current)
        return state, current

    controls = {key: base[key] for key in ("damping", "carcass_temperature_k", "angular_speed_rad_s",
                                          "plane_normal", "plane_offset", "ramp", "time_scale_s")}
    scalar_settings = (base["step_factor"], base["outer_pressure_pa"], base["rotational_blend"],
                       *base["selected_force"], *base["selected_torque"])
    if not all(map(math.isfinite, scalar_settings)) or base["step_factor"] < 0:
        raise ValueError("Invalid source calibration controls")
    controls.update(axisymmetric=False, fixed_pressure=True, pressure_pa=base["gas"]["pressure_pa"])
    try:
        result = calibrate(controls, tuple(g.outer for g in geometry_from_tgm(model)), prepare=prepare,
                           evaluate=evaluate, advance=advance)
    except UnsupportedMeshMaterial:
        return source_calibration(model, base)
    return dict(timeScaleSeconds=result.timestep, trials=[asdict(trial) for trial in result.trials],
                elapsedSeconds=monotonic()-started)
