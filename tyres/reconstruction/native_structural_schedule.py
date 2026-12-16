"""One native solver call per prepared structural test or work budget."""

import ctypes as ct
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
from time import monotonic
from .qsa_native_inventory import matches_native_sources

from .native_axisymmetric import DOUBLE_PTR, History, Mesh, Metric, Settings, State
from .qsa_automated import AdaptiveHistory
from .qsa_convergence import CompletionMetric
from .qsa_patch_resident import MAX_FULL_STEPS, NATIVE_SOURCES as WORKSPACE_SOURCES, StructuralResidentPatch


NATIVE_SOURCES = tuple(dict.fromkeys((*WORKSPACE_SOURCES, "rf2_qsa_axisymmetric.c", "rf2_qsa_axisymmetric.h",
                                    "rf2_qsa_structural_schedule.c", "rf2_qsa_structural_schedule.h")))
STOPS = ("step_limit", "wall_time_limit", "converged_block")
CASE_LIMIT = 60000
MAX_AXIS_STEPS = 4_800_000
U = ct.c_uint32
D = ct.c_double


class CAxisSchedule(ct.Structure):
    _fields_ = [(name, U) for name in ("steps", "boundaries", "display_counter", "display_expansions")] + [
        ("stop", ct.c_int), ("terminal_display_pending", ct.c_int), ("metric", Metric)]


class CWorkspaceSchedule(ct.Structure):
    _fields_ = [(name, U) for name in ("steps", "boundaries", "getter_calls", "refreshes")] + [
        ("stop", ct.c_int), ("last_metric_valid", ct.c_int), ("boundary_complete", ct.c_int),
        ("boundary_metric", D * 5)]


@dataclass(frozen=True)
class AxisStage:
    steps: int
    boundaries: int
    display_counter: int
    display_expansions: int
    terminal_display_pending: bool
    stopped: str
    history: AdaptiveHistory
    metric: CompletionMetric


@dataclass(frozen=True)
class WorkspaceStage:
    steps: int
    boundaries: int
    getter_calls: int
    rotation_refreshes: int
    stopped: str
    last_metric: CompletionMetric | None


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _limits(steps, max_steps, max_seconds, limit=CASE_LIMIT):
    if (type(max_steps) is not int or not 1 <= max_steps <= limit - steps or
            type(max_seconds) not in (int, float) or not math.isfinite(max_seconds) or max_seconds < 0):
        raise ValueError("Invalid native structural scheduling budget")


class NativeStructuralSchedule:
    def __init__(self, path):
        self.path = Path(path).resolve(strict=True)
        stamp = self.path.with_suffix(".build.json")
        if stamp.is_file():
            manifest = json.loads(stamp.read_text())
            expected = manifest["output_sha256"]
        else:
            stamp = self.path.with_name("manifest.json")
            manifest = json.loads(stamp.read_text())
            expected = manifest["artifacts"][self.path.name]
        native = Path(__file__).resolve().parents[1] / "tools/native"
        self.sha256 = _sha(self.path)
        if self.sha256 != expected or not matches_native_sources(manifest["sources"], native, NATIVE_SOURCES):
            raise ValueError("Native structural schedule source or library fingerprint differs")
        self.manifest_sha256 = _sha(stamp)
        self.dll = ct.CDLL(str(self.path))
        self._axis = self.dll.rf2_qsa_schedule_axis
        self._axis.argtypes = [ct.POINTER(Mesh), ct.POINTER(Settings), ct.POINTER(State),
            ct.POINTER(History), DOUBLE_PTR, DOUBLE_PTR, U, U, U, D, D, ct.POINTER(CAxisSchedule)]
        self._axis.restype = ct.c_int
        self._workspace = self.dll.rf2_qsa_schedule_workspace
        self._workspace.argtypes = [ct.c_void_p, U, D, ct.POINTER(CWorkspaceSchedule)]
        self._workspace.restype = ct.c_int

    def axis(self, solver, history, *, step_factor, time_scale, total_mass,
             display_counter, max_steps, max_seconds=0., case_limit=CASE_LIMIT):
        steps = (solver._state.counter + 1) & 0xffffffff
        if type(case_limit) is not int or not CASE_LIMIT <= case_limit <= MAX_AXIS_STEPS:
            raise ValueError("Invalid axisymmetric case limit")
        _limits(steps, max_steps, max_seconds, case_limit)
        if (getattr(solver, "_structural_schedule_complete", False)
                or type(display_counter) is not int or not 0 <= display_counter <= 0xffffffff
                or not all(math.isfinite(x) and x >= 0. for x in (step_factor, time_scale, total_mass))
                or any(type(n) is not int or not 0 <= n <= 0xffffffff
                       for n in (history.counter, history.stagnant_samples))):
            raise ValueError("Invalid axisymmetric schedule state or pending terminal display")
        if steps + max_steps > CASE_LIMIT:
            return self._extended_axis(solver, history, steps, steps + max_steps, display_counter,
                                       max_seconds, step_factor=step_factor, time_scale=time_scale,
                                       total_mass=total_mass)
        solver._settings.step_factor, solver._settings.time_scale = step_factor, time_scale
        c_history = History(history.counter, history.stagnant_samples, history.previous_mean,
                            history.previous_previous_mean, history.reference_mean)
        output = CAxisSchedule()
        solver._invoke(self._axis, ct.byref(solver.mesh), ct.byref(solver._settings), ct.byref(solver._state),
                       ct.byref(c_history), solver._display_sin, solver._display_cos, display_counter, max_steps,
                       round(max(0., 1. - step_factor) * 1000.), total_mass, max_seconds, ct.byref(output))
        metric = output.metric
        solver.completion_checked = bool(metric.completion_checked)
        adaptive = AdaptiveHistory(c_history.counter, c_history.previous_mean,
                                   c_history.previous_previous_mean, c_history.reference_mean,
                                   c_history.stagnant_samples)
        result = AxisStage(output.steps, output.boundaries, output.display_counter, output.display_expansions,
                           bool(output.terminal_display_pending), STOPS[output.stop], adaptive,
                           CompletionMetric(metric.active_sum, metric.scaled_sum, metric.maximum, metric.mean,
                               metric.error, metric.threshold, metric.progress, metric.error <= metric.threshold,
                               solver.count, True))
        return self._record_axis(solver, result)

    def _extended_axis(self, solver, history, steps, limit, display_counter, max_seconds, **settings):
        """Continue the same native state beyond the released scheduler's 60k ceiling."""
        deadline = monotonic() + max_seconds if max_seconds else None
        boundaries = expansions = 0
        if steps < CASE_LIMIT:
            stage = self.axis(solver, history, **settings, display_counter=display_counter,
                              max_steps=CASE_LIMIT - steps, max_seconds=max_seconds)
            if stage.stopped != "step_limit":
                return stage
            steps, history, display_counter = stage.steps, stage.history, stage.display_counter
            boundaries, expansions = stage.boundaries, stage.display_expansions

        # The block kernel has no scheduler ceiling. Keep absolute counters,
        # including a resume inside a block, and observe before terminal display.
        stop, pending = "step_limit", False
        while steps < limit:
            chunk = min(limit - steps, 1000 - steps % 1000)
            history, metric = solver.advance(history, chunk, **settings)
            steps += chunk
            if solver.completion_checked:
                boundaries += 1
                if metric.complete:
                    display_counter = (display_counter + 1) & 0xffffffff
                    pending = display_counter % 8 == 0
                    stop = "converged_block"
                    break
                display_counter, expanded = solver.apply_display(display_counter)
                expansions += int(expanded)
                solver.refresh()
                solver.refresh()
            if deadline is not None and monotonic() >= deadline:
                stop = "wall_time_limit"
                break
        return self._record_axis(solver, AxisStage(steps, boundaries, display_counter,
                                 expansions, pending, stop, history, metric))

    @staticmethod
    def _record_axis(solver, result):
        solver._structural_schedule_complete = result.stopped == "converged_block"
        if result.terminal_display_pending:
            solver._terminal_display_pending = result
        return result

    @staticmethod
    def finish_display(solver, result):
        """Apply the terminal display after the result observer used the state."""
        if not result.terminal_display_pending:
            return False
        if getattr(solver, "_terminal_display_pending", None) is not result:
            raise ValueError("The terminal display is no longer pending for this solver")
        solver._invoke(solver.library.rf2_axisymmetric_expand_display,
                       ct.byref(solver.mesh), ct.byref(solver._state), solver._display_sin, solver._display_cos)
        solver._terminal_display_pending = None
        return True

    def workspace(self, solver, *, max_steps, max_seconds=0.):
        case_limit = solver.step_limit if isinstance(solver, StructuralResidentPatch) else CASE_LIMIT
        _limits(solver.steps, max_steps, max_seconds, case_limit)
        if (solver.library.path != self.path or not solver.handle.value or solver._error
                or (solver.recent_completion is not None and solver.recent_completion.complete)):
            raise ValueError("Active workspace from the same structural schedule library required")
        limit = solver.steps + max_steps
        if limit > CASE_LIMIT:
            return self._extended_workspace(solver, limit, max_seconds)
        output = CWorkspaceSchedule()
        solver._error = self._workspace(solver.handle, max_steps, max_seconds, ct.byref(output))
        solver._check(solver._error, "structural schedule")
        solver._read_view()
        solver.steps = output.steps
        solver.getter_calls += output.getter_calls
        solver.refreshes += output.refreshes
        if output.boundaries:
            summed, maximum, mean, error, progress = output.boundary_metric
            solver.recent_completion = CompletionMetric(summed, summed, maximum, mean, error,
                solver.config.threshold, progress, bool(output.boundary_complete), solver.view.count, False)
        metric = solver.recent_completion if output.last_metric_valid else None
        return WorkspaceStage(output.steps, output.boundaries, output.getter_calls, output.refreshes,
                              STOPS[output.stop], metric)

    def _extended_workspace(self, solver, limit, max_seconds):
        """Advance the original resident kernel beyond the C scheduler's budget."""
        deadline = monotonic() + max_seconds if max_seconds else None
        boundaries = getters = refreshes = 0
        metric = None
        if solver.steps < CASE_LIMIT:
            stage = self.workspace(solver, max_steps=CASE_LIMIT - solver.steps, max_seconds=max_seconds)
            if stage.stopped != "step_limit":
                return stage
            boundaries, getters, refreshes = stage.boundaries, stage.getter_calls, stage.rotation_refreshes
            metric = stage.last_metric
            if deadline is not None and monotonic() >= deadline:
                return WorkspaceStage(solver.steps, boundaries, getters, refreshes, "wall_time_limit", metric)

        stop = "step_limit"
        while solver.steps < limit:
            block = solver.advance(min(limit - solver.steps, 100 - solver.steps % 100))
            getters += block.getters
            refreshes += block.rotation_refreshes
            metric = block.completion
            if metric is not None:
                boundaries += 1
                if metric.complete:
                    stop = "converged_block"
                    break
            if deadline is not None and monotonic() >= deadline:
                stop = "wall_time_limit"
                break
        return WorkspaceStage(solver.steps, boundaries, getters, refreshes, stop, metric)
