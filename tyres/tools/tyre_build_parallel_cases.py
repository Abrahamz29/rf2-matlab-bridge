"""Compute consecutive Patch cases concurrently and admit ordinary C endpoints in order."""

from concurrent.futures import ThreadPoolExecutor
import ctypes
from dataclasses import dataclass, field, replace
import hashlib
from queue import Empty, Queue
import struct
from threading import Event, Lock, local
from time import monotonic

from tyres.tools.tyre_build_backend import sha
from tyres.tools.tyre_build_grid_patch import (
    PATCH_CASES, TESTS_PER_CASE, patch_time_scale_override, publish_resident_patch_progress,
)
from tyres.tools.tyre_build_grid_patch_resident import ResidentGridPatch
from tyres.tools.tyre_build_patch_terminal import converged_progress


_CASE_GATE_STEPS = 8
_UINT32_MASK = 0xFFFFFFFF


def _native_signature(resident):
    """Hash the native state and configuration, excluding the absolute history offset."""
    config, view = resident.config, resident.view
    count, cells, profile = view.count, view.cell_count, config.N
    arrays = {
        "m": (count, 8), "g": (profile, 8), "indices": (8 * cells, 4),
        "reference": (24 * cells, 8), "scales": (cells, 8), "maps": (120 * cells, 8),
        "ends": (8, 4), "links": (32 * profile, 8), "anchor_targets": (3 * count, 8),
        "anchor_k": (profile, 8), "plane_k": (profile, 8),
    }
    digest = hashlib.sha256()

    def update(address, size):
        digest.update((ctypes.c_ubyte * size).from_address(address))

    address = ctypes.addressof(config)
    for name, kind in config._fields_:
        if name in arrays:
            length, size = arrays[name]
            update(ctypes.cast(getattr(config, name), ctypes.c_void_p).value, length * size)
        else:
            offset = getattr(type(config), name).offset
            update(address + offset, ctypes.sizeof(kind))
    for name, length in (("positions", 3 * count), ("velocities", 3 * count),
                         ("forces", 3 * count), ("contact", count), ("records", 230 * cells)):
        update(ctypes.cast(getattr(view, name), ctypes.c_void_p).value, length * 8)
    for name in ("control", "metric", "status"):
        digest.update(bytes(getattr(view, name)))
    # C uses only history_counter & 3. The other regulator values and the
    # native step counter, including its material refresh phase, stay exact.
    digest.update(struct.pack("=I4d", int(view.history[0]) & 3, *view.history[1:]))
    digest.update(struct.pack("=3d", resident.feedback.width_parameter, *resident.feedback.patch_force))
    return digest.digest()


@dataclass(frozen=True)
class _Candidate:
    ordinal: int
    signature: bytes
    seed_sha: str
    initial_counter: int
    progress: object
    setup_seconds: float
    solver_seconds: float


@dataclass
class _CaseWork:
    case: int
    capacity: int
    cancelled: Event = field(default_factory=Event)
    buffer_drained: Event = field(default_factory=Event)
    buffer_full: Event = field(default_factory=Event)
    future: object = None

    def __post_init__(self):
        self.results = Queue(maxsize=self.capacity)


class ParallelPatchCases:
    """Keep the live case and one following case in separate native workspaces."""

    def __init__(self, session, structural_result, library, *, workers, deadline):
        self.session = session
        self.structure = structural_result
        self.library = library
        self.deadline = deadline
        self.worker_budget = workers
        self.workers = workers // 2
        self.current_case = None
        self.active = self.ahead = None
        self.pool = None
        self._counter_lock = Lock()
        self._worker_state = local()
        self._worker_sessions = set()
        self._counts = dict(casesStarted=0, verifiedCases=0, reusedTests=0, reusedSteps=0,
                            verificationSteps=0, speculativeSteps=0, workerAdmissions=0)
        self._fallbacks = {}
        grid = session.source.grid
        reference = grid.reference
        cells = (grid.node_count - 1) * (reference["layers"] - 1) * grid.sections
        # A buffered result owns packed rotations and Python coordinate
        # tuples. Bound the queue on the actual mesh and keep spare room for
        # workspaces, binding caches and the state currently being published.
        estimated_bytes = 720 * cells + 448 * len(reference["positions"])
        self.capacity = min(TESTS_PER_CASE, (96 * 1024**2) // max(1, estimated_bytes))
        self.reason = ""
        if self.workers == 0:
            self.reason = "requires_two_workers"
        elif getattr(session.source.workspace, "fast_io", None) is None:
            self.reason = "native_terminal_capture_unavailable"
        elif self.capacity == 0:
            self.reason = "mesh_exceeds_buffer_budget"

    def __enter__(self):
        if not self.reason:
            self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="qsa-patch-case")
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        for work in (self.active, self.ahead):
            if work is not None:
                work.cancelled.set()
                work.buffer_drained.set()
        if self.pool is not None:
            self.pool.shutdown(wait=True, cancel_futures=True)
        for workspace in self._worker_sessions:
            workspace.close_test(release=True)
        self._worker_sessions.clear()

    def _time_left(self):
        return self.deadline - monotonic()

    def _count(self, field, value=1):
        with self._counter_lock:
            self._counts[field] += value

    def report(self):
        with self._counter_lock:
            counts = dict(self._counts)
        return dict(requested=True, enabled=self.pool is not None, fallbackReason=self.reason,
                    speculativeWorkers=self.workers if self.pool is not None else 0,
                    rejectedCases=dict(self._fallbacks), **counts)

    def foreground_workers(self):
        ahead = self.ahead
        reserved = self.workers if (ahead is not None and not ahead.future.done()
                                    and not ahead.buffer_full.is_set()) else 0
        return self.worker_budget - reserved

    def _continue(self, work):
        return not work.cancelled.is_set() and self._time_left() > 0.

    def _workspace(self):
        existing = getattr(self._worker_state, "workspace", None)
        if existing is not None:
            if sha(self.structure) != existing.source.identity["structuralResultSha256"]:
                raise ValueError("The structural result changed between speculative Patch cases")
            return existing
        identity = self.session.source.identity
        workspace = ResidentGridPatch(self.structure, self.library, workers=self.workers,
            use_structural_time_scale="patchTimeScaleFactor" in identity,
            time_scale_override=patch_time_scale_override(identity))
        if workspace.source.identity != self.session.source.identity:
            raise ValueError("A speculative workspace must use the same admitted sources")
        self._worker_state.workspace = workspace
        with self._counter_lock:
            self._worker_sessions.add(workspace)
            self._counts["workerAdmissions"] += 1
        return workspace

    def _wait_for_room(self, work):
        while work.results.full() and self._continue(work):
            work.buffer_drained.clear()
            if not work.results.full():
                break
            work.buffer_full.set()
            work.buffer_drained.wait(timeout=.1)
        work.buffer_full.clear()
        return self._continue(work)

    def _solve_case(self, work):
        if not self._continue(work):
            return
        solver = self._workspace()
        try:
            latest = earlier = None
            for test in range(TESTS_PER_CASE):
                if not self._wait_for_room(work):
                    return
                start = monotonic()
                ordinal = work.case * TESTS_PER_CASE + test
                admitted = solver.prepare_case_proposal(ordinal, latest, earlier)
                try:
                    solver.open_test(admitted)
                    resident = solver._resident
                    integration = monotonic()
                    if test == 0:
                        self._count("speculativeSteps", resident.advance(_CASE_GATE_STEPS).steps)
                    signature = _native_signature(resident)
                    while resident.steps < resident.step_limit and self._continue(work):
                        before = resident.steps
                        status = resident.advance(min(100 - before % 100, resident.step_limit - before))
                        self._count("speculativeSteps", status.steps - before)
                        if status.completion and status.completion.complete:
                            break
                    if (not self._continue(work) or not resident.recent_completion
                            or not resident.recent_completion.complete):
                        return
                    progress = converged_progress(resident)
                    candidate = _Candidate(ordinal, signature, admitted.position_proof["selected_sha256"],
                        admitted.history.counter, progress, integration - start, monotonic() - integration)
                finally:
                    solver.close_test()
                if self._continue(work):
                    work.results.put_nowait(candidate)
                earlier, latest = latest, progress
        except Exception:
            # A failed native reset can leave an unusable worker team.
            solver.close_test(release=True)
            with self._counter_lock:
                self._worker_sessions.discard(solver)
            self._worker_state.workspace = None
            raise

    def _start_case(self, case):
        if not self.pool or case >= PATCH_CASES or self._time_left() < 1:
            return None
        work = _CaseWork(case, self.capacity)
        work.future = self.pool.submit(self._solve_case, work)
        self._count("casesStarted")
        return work

    def _take(self, work):
        while self._time_left() >= 1:
            try:
                received = work.results.get(timeout=min(.1, self._time_left()))
            except Empty:
                if work.future.done():
                    # Preserve any last endpoint put just before the worker exited.
                    try:
                        received = work.results.get_nowait()
                    except Empty:
                        work.future.result()
                        return None
                else:
                    continue
            work.buffer_drained.set()
            return received
        return None

    def _reject(self, reason):
        work, self.active = self.active, None
        self._fallbacks[work.case] = reason
        work.cancelled.set()
        work.buffer_drained.set()

    def try_publish(self, ordinal, out, *, previous_report, resume):
        """Return a canonical report or let the caller run its normal serial path."""
        if self.pool is None:
            return None
        case, test = divmod(ordinal, TESTS_PER_CASE)
        if case != self.current_case:
            self.current_case = case
            self.active, self.ahead = self.ahead, self._start_case(case + 1)
        work = self.active
        if work is None or resume is not None:
            return None
        try:
            candidate = self._take(work)
        except (ValueError, RuntimeError, OSError, MemoryError):
            self._reject("speculation_failed")
            return None
        if candidate is None or candidate.ordinal != ordinal:
            self._reject("no_converged_proposal")
            return None
        if self._time_left() < 1:
            return None

        validation_start = monotonic()
        admitted = self.session.prepare(previous_report=previous_report)
        if (admitted.provenance["ordinal"] != ordinal or admitted.steps
                or admitted.position_proof["selected_sha256"] != candidate.seed_sha):
            self._reject("initial_positions_differ")
            return None
        try:
            self.session.set_workers(1)
            self.session.open_test(admitted)
            actual = self.session._resident
            if test == 0:
                self._count("verificationSteps", actual.advance(_CASE_GATE_STEPS).steps)
            matched = _native_signature(actual) == candidate.signature
        finally:
            self.session.close_test()
        if not matched:
            self._reject("native_initial_state_differs")
            return None

        progress = candidate.progress
        if progress.history.counter != ((candidate.initial_counter + progress.steps) & _UINT32_MASK):
            raise ValueError("The speculative C history count differs from its integration")
        history = replace(progress.history, counter=(admitted.history.counter + progress.steps) & _UINT32_MASK)
        progress = replace(progress, history=history)
        result = publish_resident_patch_progress(self.session, out, admitted, progress,
            total_getters=progress.getter_calls, setup_seconds=candidate.setup_seconds + monotonic() - validation_start,
            solver_seconds=candidate.solver_seconds)
        if test == 0:
            self._count("verifiedCases")
        self._count("reusedTests")
        self._count("reusedSteps", progress.steps)
        return result
