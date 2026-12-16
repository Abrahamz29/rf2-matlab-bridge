"""Resident fixed-control Patch advance with ordinary checkpoint states."""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass, replace
import hashlib
import json
import math
from pathlib import Path
import sys
from .qsa_native_inventory import matches_native_sources
from time import monotonic

from .qsa_automated import AdaptiveHistory
from .qsa_convergence import CompletionMetric, native_total_mass
from .qsa_fast_backend import _array, _unpack, _vectors
from .qsa_feedback import feedback_prepare
from .qsa_initial_forces import selection_descriptor
from .qsa_patch_contact_solver import PatchContactProgress


DP = ct.POINTER(ct.c_double)
UP = ct.POINTER(ct.c_uint32)
LEGACY_MAX_WORKERS = 8
MAX_WORKERS = 64
MAX_FULL_STEPS = 180_000
NATIVE_SOURCES = (
    "rf2_qsa_patch_workspace.c", "rf2_qsa_patch_workspace.h",
    "rf2_qsa_fast_block_v4.c", "rf2_qsa_fast_block_v3.c", "rf2_qsa_fast.c",
    "rf2_bulk_batch.c", "rf2_bulk.c", "rf2_qsa_stages.c",
    "rf2_bulk_windows_workers.h",
)


class Config(ct.Structure):
    _fields_ = [
        ("N", ct.c_int), ("L", ct.c_int), ("S", ct.c_int),
        ("m", DP), ("g", DP), ("cutoff", ct.c_double), ("edge", ct.c_uint32),
        ("fraction", ct.c_double), ("loads", ct.c_double * 10),
        ("cell_count", ct.c_uint32), ("indices", UP), ("reference", DP),
        ("scales", DP), ("maps", DP), ("ends", UP), ("links", DP),
        ("anchor_targets", DP), ("anchor_k", DP), ("plane_k", DP),
        ("normal", ct.c_double * 3), ("plane_offset", ct.c_double),
        ("inner_pressure", ct.c_double), ("outer_pressure", ct.c_double),
        ("step_factor", ct.c_double), ("time_scale", ct.c_double),
        ("threshold", ct.c_double), ("stagnant_limit", ct.c_int),
        ("getters_per_block", ct.c_int),
    ]


class Initial(ct.Structure):
    _fields_ = [
        ("steps", ct.c_int), ("step_counter", ct.c_uint32),
        ("history_counter", ct.c_uint32), ("stagnant_samples", ct.c_uint32),
        ("previous_mean", ct.c_double), ("previous_previous_mean", ct.c_double),
        ("reference_mean", ct.c_double), ("ramp", ct.c_double), ("damping", ct.c_double),
    ]


class View(ct.Structure):
    _fields_ = [
        ("count", ct.c_int), ("cell_count", ct.c_uint32),
        ("positions", DP), ("velocities", DP), ("forces", DP),
        ("contact", DP), ("records", DP), ("control", ct.c_double * 2),
        ("history", ct.c_double * 5), ("metric", ct.c_double * 5),
        ("status", ct.c_int * 6), ("error", ct.c_int),
    ]


@dataclass(frozen=True)
class PatchBlock:
    steps: int
    getters: int
    rotation_refreshes: int
    completion: CompletionMetric | None


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class PatchWorkspaceLibrary:
    def __init__(self, path):
        path = Path(path).resolve(strict=True)
        stamp = path.with_suffix(".build.json")
        if stamp.is_file():
            manifest = json.loads(stamp.read_text())
            output_hash = manifest["output_sha256"]
        else:
            stamp = path.with_name("manifest.json")
            manifest = json.loads(stamp.read_text())
            output_hash = manifest["artifacts"][path.name]
        source = Path(__file__).resolve().parents[1] / "tools/native"
        if _sha(path) != output_hash or not matches_native_sources(manifest["sources"], source, NATIVE_SOURCES):
            raise ValueError("Resident Patch library/source fingerprint mismatch")
        self.path = path
        self.binary_sha256 = output_hash
        self.manifest_sha256 = _sha(stamp)
        self.dll = ct.CDLL(str(path))
        maximum = getattr(self.dll, "rf2_patch_max_worker_count", None)
        self.max_workers = LEGACY_MAX_WORKERS if sys.platform == "win32" else 1
        if maximum is not None:
            maximum.argtypes = []
            maximum.restype = ct.c_uint
            self.max_workers = maximum()
            if not 1 <= self.max_workers <= MAX_WORKERS:
                raise ValueError("Resident Patch library advertised an invalid worker limit")
        handle = ct.c_void_p
        bindings = (
            ("rf2_patch_create", ct.c_int,
             (ct.POINTER(Config), ct.POINTER(Initial), *([DP] * 5), ct.POINTER(handle))),
            ("rf2_patch_reset", ct.c_int,
             (handle, ct.POINTER(Config), ct.POINTER(Initial), *([DP] * 5))),
            ("rf2_patch_set_worker_count", ct.c_int, (handle, ct.c_uint)),
            ("rf2_patch_advance", ct.c_int, (handle, ct.c_int)),
            ("rf2_patch_get_view", ct.c_int, (handle, ct.POINTER(View))),
            ("rf2_patch_destroy", None, (handle,)),
        )
        for name, result, arguments in bindings:
            function = getattr(self.dll, name)
            function.restype = result
            function.argtypes = arguments


class ResidentPatch:
    """Own fixed-control state for one Patch test; materialize at handoff.

    The supplied fast backend's borrowed statics must remain unchanged while
    this object is open. An exported state includes all refreshed rotations.
    """

    step_limit = 60_000

    def __init__(self, library, *, fast, state, contact, history, steps, gas,
                 step_factor, time_scale_s, goal_load_n, getters_per_block=2):
        self._create(library, None, fast=fast, state=state, contact=contact, history=history,
                     steps=steps, gas=gas, step_factor=step_factor, time_scale_s=time_scale_s,
                     goal_load_n=goal_load_n, getters_per_block=getters_per_block)

    @classmethod
    def _from_candidate_vectors(cls, library, vectors, **arguments):
        trial = cls.__new__(cls)
        trial._create(library, vectors, **arguments)
        return trial

    def _create(self, library, vectors, **arguments):
        self.library = library
        self.handle = ct.c_void_p()
        self.view = View()
        self._bind(reset=False, vectors=vectors, **arguments)

    def reset(self, *, fast, state, contact, history, steps, gas,
              step_factor, time_scale_s, goal_load_n, getters_per_block=2):
        """Rebind a new test without reallocating C arenas; failure is atomic.

        The new fast backend must own distinct mutable packed records. Do not
        repack/mutate this object's old fast backend before reset succeeds.
        """
        if not self.handle.value:
            raise ValueError("Cannot reset a closed resident Patch workspace")
        if fast is self.fast or fast.packed is self.fast.packed:
            raise ValueError("Reset requires independently owned new packed arrays")
        self._bind(fast=fast, state=state, contact=contact, history=history, steps=steps,
                   gas=gas, step_factor=step_factor, time_scale_s=time_scale_s,
                   goal_load_n=goal_load_n, getters_per_block=getters_per_block, reset=True)

    def _bind(self, *, fast, state, contact, history, steps, gas,
              step_factor, time_scale_s, goal_load_n, getters_per_block=2, reset, vectors=None):
        inputs = fast.inputs
        if (not gas.fixed_pressure or not math.isfinite(goal_load_n) or goal_load_n > 0 or
                inputs.get("target_x", 0.) != 0. or inputs.get("target_z", 0.) != 0. or
                (state.width_parameter > 0. if any(state.patch_force) else state.width_parameter != -1.) or
                state.masses != fast.masses or state.bulk_groups is not fast.packed.groups or
                type(steps) is not int or not 0 <= steps < self.step_limit or
                state.step_counter != ((steps - 1) & 0xffffffff) or getters_per_block not in (0, 2)):
            raise ValueError("Fixed-control resident Patch admission failed")
        if (not isinstance(history, AdaptiveHistory) or
                not 0 <= history.counter <= 0xffffffff or not 0 <= history.stagnant_samples <= 0xffffffff or
                len(contact) != fast.count or not math.isfinite(step_factor) or
                not math.isfinite(time_scale_s) or step_factor < 0 or time_scale_s < 0):
            raise ValueError("Valid resident Patch state and controller required")
        feedback = feedback_prepare(state.positions, state.velocities, fast.masses,
            fast.geometry_y, layers=fast.L, sections=fast.S, target_x=0., target_z=0.,
            patch_force=state.patch_force, width_parameter=state.width_parameter,
            plane_offset=state.plane_offset, _validated=True)
        # With zero displacement targets, any automatic width derives only
        # from the immutable profile and the fixed plane offset.
        selection = selection_descriptor(fast.geometry_y, feedback.width_parameter)
        loads = (inputs.get("angular_speed", 0.), inputs.get("rotational_blend", 0.),
                 *feedback.patch_force, *inputs.get("selected_force", (0., 0., 0.)),
                 *inputs.get("selected_torque", (0., 0., 0.)))
        if len(loads) != 10:
            raise ValueError("Complete resident Patch load vector required")
        packed = fast.packed
        threshold = (native_total_mass(state.masses) + 8.0) * .001
        config = Config(
            fast.N, fast.L, fast.S, fast.mass_array, fast.geometry_array,
            selection.radial_cutoff, selection.edge, selection.edge_fraction, (ct.c_double * 10)(*loads),
            len(packed.cells), packed.indices, packed.reference, packed.scales,
            packed.maps, packed.ends, fast.links, fast.targets, fast.anchor_array, fast.plane_array,
            (ct.c_double * 3)(*fast.normal), state.plane_offset, gas.pressure_pa,
            inputs["outer_pressure"], step_factor, time_scale_s, threshold,
            round(max(0., 1. - step_factor) * 1000.), getters_per_block)
        initial = Initial(steps, state.step_counter, history.counter, history.stagnant_samples,
                          history.previous_mean, history.previous_previous_mean,
                          history.reference_mean, state.ramp, state.damping)
        if vectors is None:
            dynamic = tuple(_vectors(values) for values in (state.positions, state.velocities, state.forces))
        else:
            expected_type = ct.c_double * (3 * fast.count)
            if len(vectors) != 3 or any(type(buf) is not expected_type for buf in vectors):
                raise ValueError("Three exact-size native XYZ buffers required for a Patch proposal")
            dynamic = vectors
        if any(len(values) != 3 * fast.count for values in dynamic):
            raise ValueError("Complete resident Patch dynamic vectors required")
        # Keep the old fast/config ownership graph intact until C accepts the
        # new test. Neither failed validation nor incompatible capacity mutates it.
        if reset:
            self._check(self.library.dll.rf2_patch_reset(self.handle, ct.byref(config),
                ct.byref(initial), *dynamic, _array(contact), packed.records), "reset")
        else:
            self._check(self.library.dll.rf2_patch_create(ct.byref(config), ct.byref(initial),
                *dynamic, _array(contact), packed.records, ct.byref(self.handle)), "create")
        self.fast, self.config, self.feedback, self.state = fast, config, feedback, state
        self.steps, self.getter_calls, self.refreshes = steps, 0, 0
        self.recent_completion, self._error = None, 0
        try:
            self._read_view()
        except Exception:
            self.close()
            raise

    @staticmethod
    def _check(error, stage):
        if error:
            raise ValueError(f"Resident Patch {stage} failed ({error})")

    def _read_view(self):
        if not self.handle.value or self._error:
            raise ValueError("Resident Patch workspace is unavailable")
        self._check(self.library.dll.rf2_patch_get_view(self.handle, ct.byref(self.view)), "view")
        self._check(self.view.error, "view state")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        if self.handle.value:
            self.library.dll.rf2_patch_destroy(self.handle)
            self.handle = ct.c_void_p()

    def set_worker_count(self, workers):
        if type(workers) is not int or not 1 <= workers <= self.library.max_workers or not self.handle.value:
            raise ValueError(f"An open Patch workspace and 1..{self.library.max_workers} workers are required")
        self._check(self.library.dll.rf2_patch_set_worker_count(self.handle, workers), "set worker count")

    def advance(self, max_steps):
        if type(max_steps) is not int or not 1 <= max_steps <= 100 or self.steps + max_steps > self.step_limit:
            raise ValueError(f"Resident Patch advance requires 1..100 steps within the {self.step_limit // 1000}k ceiling")
        if not self.handle.value or self._error or (self.recent_completion and self.recent_completion.complete):
            raise ValueError("Resident Patch cannot advance after completion or closure")
        self._error = self.library.dll.rf2_patch_advance(self.handle, max_steps)
        self._check(self._error, "advance")
        self._read_view()
        current, complete, metric_valid, getters, counter, refreshes = self.view.status
        if not self.steps < current <= self.steps + max_steps or (counter & 0xffffffff) != ((current - 1) & 0xffffffff):
            raise ValueError("Resident Patch returned inconsistent step status")
        completion = None
        if metric_valid:
            summed, maximum, mean, error, progress = self.view.metric
            completion = CompletionMetric(summed, summed, maximum, mean, error, self.config.threshold,
                                          progress, bool(complete), self.view.count, False)
            self.recent_completion = completion
        self.steps = current
        self.getter_calls += getters
        self.refreshes += refreshes
        return PatchBlock(current, getters, refreshes, completion)

    def materialize(self, *, stopped="step_limit"):
        self._read_view()
        view = self.view
        if self.refreshes:
            records = self.fast.packed.records
            ct.memmove(records, view.records, ct.sizeof(records))
        groups = self.fast._groups(self.state.bulk_groups, bool(self.refreshes))
        current, previous, prior, reference, stagnant = view.history
        self.state = replace(self.state, positions=_unpack(view.positions, view.count),
                             velocities=_unpack(view.velocities, view.count),
                             forces=_unpack(view.forces, view.count), bulk_groups=groups,
                             ramp=view.control[0], damping=view.control[1],
                             patch_force=self.feedback.patch_force, width_parameter=self.feedback.width_parameter,
                             step_counter=view.status[4] & 0xffffffff)
        self.refreshes = 0
        if self.recent_completion and self.recent_completion.complete:
            stopped = "converged_block"
        return PatchContactProgress(self.state, tuple(view.contact[:view.count]),
                                    AdaptiveHistory(int(current), previous, prior, reference, int(stagnant)),
                                    self.steps, self.recent_completion, stopped, self.getter_calls)


class StructuralResidentPatch(ResidentPatch):
    """Use the resident kernel for extended full-mesh structural relaxation."""

    step_limit = MAX_FULL_STEPS


def advance_prepared_resident(library, *, fast, state, contact, history, steps,
                              gas, step_factor, time_scale_s, goal_load_n,
                              max_steps=100, max_seconds=120., getters_per_block=2):
    """Equivalent bounded operation for the fresh build pipeline."""
    if (type(max_steps) is not int or not 1 <= max_steps <= 60000 or
            type(max_seconds) not in (int, float) or not math.isfinite(max_seconds) or
            not 1 <= max_seconds <= 7200):
        raise ValueError("Bounded resident Patch step and time limits required")
    limit = min(60000, steps + max_steps)
    with ResidentPatch(library, fast=fast, state=state, contact=contact, history=history,
                       steps=steps, gas=gas, step_factor=step_factor, time_scale_s=time_scale_s,
                       goal_load_n=goal_load_n, getters_per_block=getters_per_block) as resident:
        started = monotonic()
        stopped = "step_limit"
        while resident.steps < limit:
            if resident.steps > steps and monotonic() - started >= max_seconds:
                stopped = "wall_time_limit"
                break
            block = resident.advance(min(100, limit - resident.steps))
            if block.completion and block.completion.complete:
                break
        return resident.materialize(stopped=stopped)
