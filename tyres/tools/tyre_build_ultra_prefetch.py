"""Speculate on static Patch coordinates while the chronological Ultra solve continues.

Workers can only read the admitted structure and the current build's freshly
confirmed first geometry. They have no Patch checkpoint path, history handoff,
publication interface or native completion role. Only the foreground session
can promote a position hint through its own target force and ordinary C100.
"""

from contextlib import ExitStack
import hashlib
import json
import math
import multiprocessing
from multiprocessing.connection import wait
from multiprocessing.shared_memory import SharedMemory
import os
from pathlib import Path
from time import monotonic

from tyres.tools import tyre_build_patch_equilibrium as eq
from tyres.tools import tyre_build_timeline as trace
from tyres.tools.tyre_build_patch_observation import TESTS_PER_CASE
from tyres.reconstruction.qsa_patch_warm_start_v1 import positions_sha256


_BUFFER_BUDGET = 32 * 1024**2
_MAX_WAIT_SECONDS = .25
_OPTIONAL_FAILURES = (eq._Rejected, ArithmeticError, ValueError, MemoryError, OSError,
                      ImportError, RuntimeError)


def _statistics():
    return dict(method="sparse_patch_equilibrium_reuse_v1", selected="reference",
                forceCalls=0, factorizations=0, iterations=0, pilotSteps=0,
                newtonSeconds=0., nativeGateSeconds=0.)


def _source_id(session):
    return hashlib.sha256(json.dumps(session.source.identity, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _cases(session):
    from tyres.reconstruction.qsa_patch_source_setup import patch_source_settings
    from tyres.reconstruction.qsa_multipoint import PLANE_NORMAL

    grid = session.source.grid
    controls = {**session.source.base, "patch_case_target_offsets": grid.patch_forces}
    eligible = []
    for case, condition in enumerate(grid.patch_conditions):
        if case == 0 or condition != grid.patch_conditions[0]:
            continue
        settings, _ = patch_source_settings(controls, axes=grid.axes,
            structural_records=grid.profiles, nodes=grid.node_count,
            sections=grid.sections, case=case, test=0, normal=PLANE_NORMAL)
        if any(settings["patch_force"]):
            eligible.append(case)
    return eligible


def _solve_chain(session, case, seed, unloaded_hash, deadline, publish, begin, obsolete):
    with trace.span("worker.solver_imports", case=case):
        import numpy as np
        from scipy.sparse import coo_matrix
        from scipy.sparse.linalg import splu
        from tyres.tools.tyre_build_grid_patch_resident import PreparedContact

    graph = graph_key = previous = latest = None
    for depth in range(TESTS_PER_CASE):
        if obsolete():
            return
        ordinal = case*TESTS_PER_CASE+depth
        with trace.test(ordinal, case, depth):
            if depth:
                trace.mark("candidate.release")
            with trace.span("background.candidate", process_cpu=True):
                started = monotonic()
                begin(ordinal, started)
                eq._check_deadline(deadline)
                prepared, settings, sweep = session._test_inputs(ordinal, session.source.base)
                entry = PreparedContact(prepared, settings, sweep, prepared.state, session.source.history,
                                        {}, {}, prepared.plane_magnitudes, 0, 0, None)
                stats = _statistics()
                with ExitStack() as lifetime:
                    _, _, force = eq._bind_static(session, entry, np, stats,
                                                  min(started+20., deadline), lifetime)
                    force.obsolete = obsolete
                    c = force.config
                    if not any(c.loads[2:4]):
                        raise eq._Rejected("target has no prescribed tangential force")
                    incidence = np.ctypeslib.as_array(c.indices, shape=(8*c.cell_count,))
                    key = (c.S, c.L, c.N, force.radius, hashlib.sha256(incidence).digest())
                    if key != graph_key:
                        eq._MeshGraph.check_capacity(c.S, c.L, c.N)
                        eq._MeshGraph.verify_topology(np, c, incidence)
                        graph = eq._MeshGraph(np, *key[:4], force.deadline)
                        graph_key = key
                    if latest is None:
                        if eq._coefficient_digest(force, strip_tangential_load=True) != unloaded_hash:
                            raise eq._Rejected("target unloaded equation differs from the accepted anchor")
                        stats["loadContinuation"] = {}
                        x, _, _ = eq._continue_tangential_load(force, graph, coo_matrix, splu, seed, stats)
                    else:
                        force.start = latest if previous is None else 2.*latest-previous
                        x, _, _ = eq._equilibrate(force, graph, coo_matrix, splu)
                    f = force(x)
                    if eq._merit(np, f) > c.threshold:
                        raise eq._Rejected("worker candidate failed the fresh full-load residual")
                    digest = eq._coefficient_digest(force)
                    publish(depth, x, digest, stats["forceCalls"], stats["factorizations"], monotonic()-started)
                    previous, latest = latest, x
            trace.resources()
        trace.flush()


def _worker(library, next_case, passed, deadline, pipe, trace_path):
    with trace.capture(trace_path, "background"):
        _run_worker(library, next_case, passed, deadline, pipe)


def _run_worker(library, next_case, passed, deadline, pipe):
    # Set before numerical imports in this spawned worker, never in the caller.
    for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
        os.environ[name] = "1"
    try:
        with trace.span("worker.imports"):
            import numpy as np
            import scipy.sparse.linalg
            from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary
            from tyres.tools.tyre_build_grid_patch_resident import ResidentGridPatch
        # Core ABI and library initialization have no tyre state.
        with trace.span("worker.library"):
            warm_library = PatchWorkspaceLibrary(library)
        with trace.span("worker.wait_structure"):
            structure, source_id, short_confirmation = pipe.recv()
        with trace.span("worker.resident_session"):
            resident = ResidentGridPatch(structure, library, workers=1, start_policy="equilibrium",
                                         short_patch_confirmation=short_confirmation)
        with resident as session:
            if (warm_library.binary_sha256 != session.source.workspace.binary_sha256
                    or _source_id(session) != source_id):
                raise ValueError("worker admission differs from the foreground source")
            with trace.span("worker.wait_anchor"):
                name, cases, unloaded_hash, nodes = pipe.recv()
            shared = SharedMemory(name=name)
            rows = np.ndarray((len(cases)*TESTS_PER_CASE+1, 3*nodes), dtype=np.float64, buffer=shared.buf)
            seed = rows[-1]
            seed.flags.writeable = False
            try:
                _work_cases(session, cases, rows, seed, unloaded_hash, deadline, next_case, passed, pipe)
            finally:
                del seed, rows
                shared.close()
        pipe.send(("done",))
    except EOFError:
        pass
    except Exception as error:
        # A deployment/import/process error in speculative work cannot fail the main solve.
        try:
            pipe.send(("failed", str(error)[:200]))
        except (OSError, EOFError):
            pass
    finally:
        pipe.close()


def _work_cases(session, cases, rows, seed, unloaded_hash, deadline, next_case, passed, pipe):
    def begin(ordinal, timestamp):
        pipe.send(("started", ordinal, timestamp))

    while monotonic() < deadline:
        # All first points are released together. Their foreground ordinal is
        # their deadline order. A free process takes the earliest unclaimed row.
        with next_case.get_lock():
            slot = next_case.value
            if slot >= len(cases):
                return
            next_case.value += 1
        case = cases[slot]
        first = case * TESTS_PER_CASE
        last = first + TESTS_PER_CASE - 1

        def obsolete():
            return passed.value >= last

        def publish(depth, x, digest, calls, factors, seconds):
            ordinal = first + depth
            dropped = passed.value >= ordinal
            retained = dropped and passed.value < last
            if not dropped:
                # The atomic completion notice is sent only after the row is written.
                rows[slot*TESTS_PER_CASE+depth] = x
            trace.mark("candidate.ready", force_calls=calls, factorizations=factors,
                       retained_for_successors=retained)
            pipe.send(("ready", ordinal, digest if not dropped else None, calls, factors, seconds, retained))

        try:
            _solve_chain(session, case, seed, unloaded_hash, deadline, publish, begin, obsolete)
        except _OPTIONAL_FAILURES as error:
            if obsolete():
                trace.mark("worker.cancelled", case=case, reason="last_deadline_passed")
                continue
            pipe.send(("rejected", case, str(error)[:200]))


class WarmPatchWorkers:
    """Processes that can initialize early but cannot solve before an anchor arrives."""

    def __init__(self, library, count, deadline):
        self.library = str(Path(library).resolve())
        self.count, self.deadline = count, deadline
        ctx = self.context = multiprocessing.get_context("spawn")
        self.next_case = ctx.Value("i", 0)
        self.passed = ctx.RawValue("i", -1)
        self.tasks = []
        self.error = ""

    def __enter__(self):
        try:
            self._spawn()
        except BaseException:
            self.stop()
            raise
        return self

    def _spawn(self):
        for lane in range(self.count):
            pipe, child = self.context.Pipe()
            process = self.context.Process(target=_worker, daemon=True,
                args=(self.library, self.next_case, self.passed, self.deadline, child, trace.directory()))
            try:
                with trace.span("worker.spawn", lane=lane):
                    process.start()
            except (OSError, ValueError, RuntimeError) as error:
                self.error = str(error)
                pipe.close()
                process.close()
                break
            finally:
                child.close()
            self.tasks.append((process, pipe))

    def __exit__(self, *_):
        self.stop()

    def stop(self):
        for process, pipe in self.tasks:
            pipe.close()
            if process.is_alive():
                process.terminate()
        for process, _ in self.tasks:
            process.join(.5)
            if process.is_alive():
                process.kill()
                process.join(.5)
            if not process.is_alive():
                process.close()
        self.tasks.clear()


class UltraPatchPrefetch:
    """Context-managed optional acceleration for one canonical equilibrium session."""

    def __init__(self, session, structural_result, pool, *, workers, deadline):
        self.session = session
        self.original = session.equilibrium
        self.structure = str(Path(structural_result).resolve())
        self.pool = pool
        self.workers, self.deadline = workers, deadline
        self.initial_workers = session.workers
        self.done = set()
        self.running = {}
        self.samples = {}
        self.fallback_seconds = None
        self.ready = {}
        self.slots = {}
        self.shared = self.pending_anchor = self.anchor = self.tip = None
        self.anchor_directory = self.anchor_fingerprints = None
        self.nodes = 0
        self.entered = self.started = False
        self.reason = ""
        self.errors = {}
        self.counts = dict(backgroundProcesses=0, workerForceCalls=0, workerFactorizations=0,
                           readyTests=0, acceptedTests=0, rejectedTests=0, unavailableTests=0,
                           waitedTests=0, acceptedAfterWait=0, waitSeconds=0.,
                           lateUnusedTests=0, retainedForSuccessors=0)

    def __enter__(self):
        if self.entered:
            raise RuntimeError("Patch prefetch context already entered")
        self.entered = True
        if self.original is None or self.session.start_policy != "equilibrium":
            self.reason = "requires_equilibrium_session"
        elif self.workers != self.session.workers or self.workers < 2:
            self.reason = "requires_spare_worker"
        elif self.pool is None or not self.pool.tasks:
            self.reason = self.pool.error if self.pool is not None and self.pool.error else "no_prewarmed_worker"
        elif not math.isfinite(self.deadline) or monotonic() >= self.deadline:
            self.reason = "no_wall_budget"
        else:
            try:
                self._admit()
            except _OPTIONAL_FAILURES as error:
                self.reason = str(error) or type(error).__name__
                self._stop()
        return self

    def _admit(self):
        self.cases = _cases(self.session)
        if not self.cases:
            self.reason = "no_eligible_target"
            self._stop()
            return
        source_id = _source_id(self.session)
        short = "shortPatchConfirmation" in self.session.source.identity
        for process, pipe in self.pool.tasks:
            try:
                pipe.send((self.structure, source_id, short))
            except (EOFError, OSError) as error:
                self.errors[str(process.name)] = str(error)
                self.done.add(process.pid)
        self.counts["backgroundProcesses"] = len(self.pool.tasks) - len(self.done)
        self._collect()
        if self._active():
            self.session.equilibrium = self
        else:
            self.reason = "no_available_prewarmed_worker"
            self._stop()

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            self._stop()
        finally:
            if self.session.equilibrium is self:
                self.session.equilibrium = self.original
            self.entered = False

    def _stop(self):
        if self.pool is not None:
            self.pool.stop()
        self.ready.clear()
        if self.shared is not None:
            self.shared.close()
            self.shared.unlink()
            self.shared = None
        if self.session.workers != self.initial_workers:
            self.session.set_workers(self.initial_workers)

    def report(self):
        return dict(requested=True, enabled=self.started, fallbackReason=self.reason,
                    configuredBackgroundProcesses=self.pool.count if self.pool is not None else 0,
                    workersPerProcess=1 if self.started else 0, rejectedCases=dict(self.errors),
                    **self.counts)

    def _start(self, seed, unloaded_hash):
        import numpy as np

        cases = self.cases
        self.nodes = len(seed)
        shape = (len(cases)*TESTS_PER_CASE + 1, 3*self.nodes)
        size = shape[0] * shape[1] * 8
        if not self._active() or size > _BUFFER_BUDGET:
            self.reason = "no_eligible_target_or_buffer_budget"
            self._stop()
            return
        self.shared = SharedMemory(create=True, size=size)
        np.ndarray(shape, dtype=np.float64, buffer=self.shared.buf)[-1] = np.asarray(seed, dtype=np.float64).ravel()
        self.slots = {case: slot for slot, case in enumerate(cases)}
        self.started = True
        for case in cases:
            trace.mark("candidate.release", ordinal=case*TESTS_PER_CASE, case=case, depth=0)
        for process, pipe in self._active():
            try:
                pipe.send((self.shared.name, cases, unloaded_hash, self.nodes))
            except (EOFError, OSError) as error:
                self.errors[str(process.name)] = str(error)
                self.done.add(process.pid)

    def _active(self):
        return [(process, pipe) for process, pipe in self.pool.tasks
                if process.pid not in self.done and process.is_alive() and not pipe.closed]

    def _collect(self):
        for process, pipe in self.pool.tasks:
            if pipe.closed:
                continue
            try:
                while pipe.poll():
                    msg = pipe.recv()
                    if msg[0] == "ready":
                        _, ordinal, digest, calls, factors, seconds, retained = msg
                        self.running.pop(ordinal, None)
                        case, depth = divmod(ordinal, TESTS_PER_CASE)
                        sample = self.samples.get(depth == 0, seconds)
                        self.samples[depth == 0] = .7 * sample + .3 * seconds
                        trace.mark("candidate.collected", ordinal=ordinal, case=case, depth=depth,
                                   worker_pid=process.pid)
                        if ordinal > self.pool.passed.value and digest is not None:
                            self.ready[ordinal] = digest
                        else:
                            self.counts["lateUnusedTests"] += 1
                            if retained:
                                self.counts["retainedForSuccessors"] += 1
                        self.counts["readyTests"] += 1
                        self.counts["workerForceCalls"] += calls
                        self.counts["workerFactorizations"] += factors
                    elif msg[0] == "started":
                        _, ordinal, timestamp = msg
                        self.running[ordinal] = (process.pid, timestamp)
                    elif msg[0] == "rejected":
                        self.errors[str(msg[1])] = msg[2]
                        self.running = {o: job for o, job in self.running.items()
                                        if o // TESTS_PER_CASE != msg[1]}
                    elif msg[0] == "failed":
                        self.errors[str(process.name)] = msg[1]
                        self.done.add(process.pid)
                    elif msg[0] == "done":
                        self.done.add(process.pid)
            except (OSError, EOFError):
                pipe.close()
            if process.exitcode not in (0, None):
                self.errors[str(process.name)] = f"worker exited {process.exitcode}"
        active = len(self._active())
        if self.session.workers != self.workers-active:
            self.session.set_workers(self.workers-active)
        trace.resources(foreground_workers=self.session.workers, background_workers=active)

    def _wait_for(self, ordinal, depth, time_left):
        running = self.running.get(ordinal)
        typical = self.samples.get(depth == 0)
        if running is None or typical is None:
            return
        at = monotonic()
        remaining = max(.01, typical - (at - running[1]))
        fallback = self.fallback_seconds if self.fallback_seconds is not None else typical * .5
        if remaining >= fallback or remaining > _MAX_WAIT_SECONDS:
            return
        stop = min(self.deadline, at + time_left, at + min(_MAX_WAIT_SECONDS, fallback, 1.5 * remaining))
        if stop <= at:
            return
        self.counts["waitedTests"] += 1
        with trace.span("candidate.wait", expected_remaining_s=remaining, expected_fallback_s=fallback):
            while ordinal not in self.ready and ordinal in self.running:
                active = [pipe for process, pipe in self._active() if process.pid == running[0]]
                try:
                    readable = wait(active, timeout=max(0., stop - monotonic())) if active else ()
                except OSError:
                    readable = ()
                if not readable:
                    break
                self._collect()
                if monotonic() >= stop:
                    break
        self.counts["waitSeconds"] += monotonic() - at
        return ordinal in self.ready

    def remember_terminal(self, session, path, report, report_sha):
        self.original.remember_terminal(session, path, report, report_sha)
        ordinal = report["ordinal"]
        previous = report["provenance"]["previous"]
        link = dict(report=str(path), reportSha256=report_sha, manifestSha256=report["checkpointManifestSha256"])
        if self.anchor is not None and (session is not self.session or self.tip != (ordinal-1, previous)):
            self._stop()
            self.reason = "publication_chain_changed"
        self.tip = (ordinal, link)
        marker, self.pending_anchor = self.pending_anchor, None
        if self.started or self.reason or ordinal != 0 or session is not self.session:
            return
        stats = report.get("equilibrium") or {}
        if (marker is None or previous is not None or not report["complete"]
                or report["provenance"].get("positionBranch") != "certified_patch_equilibrium"
                or report["provenance"].get("selectedPositionsSha256") != marker
                or stats.get("selected") != "equilibrium" or not stats.get("unloadedEquationSha256")
                or report.get("patchSteps") != 100 or stats.get("pilotSteps", 0) < 100):
            self.reason = "patch_zero_anchor_unavailable"
            self._stop()
            return
        try:
            eq._check_deadline(self.deadline)
            terminal = session.terminal(path, expected_link=link)
            trace.mark("prefetch.anchor_validated")
            self.anchor_directory = terminal.row[2]
            self.anchor_fingerprints = terminal.fingerprints
            self.anchor = link
            self._start(terminal.state["positions"], stats["unloadedEquationSha256"])
        except _OPTIONAL_FAILURES as error:
            self.reason = str(error) or type(error).__name__
            self._stop()

    def _ordinary(self, session, entry, max_seconds, max_steps):
        self.pending_anchor = None
        attempt = self.original.try_candidate(session, entry, max_seconds=max_seconds, max_steps=max_steps)
        if (session is self.session and entry.provenance["ordinal"] == 0 and not self.started
                and attempt.progress is not None and attempt.bundle is not None):
            self.pending_anchor = positions_sha256(attempt.bundle.positions)
        elif session is self.session and entry.provenance["ordinal"] == 0 and not self.started:
            self.reason = "patch_zero_anchor_unavailable"
            self._stop()
        return attempt

    def try_candidate(self, session, entry, *, max_seconds, max_steps):
        started = monotonic()
        ordinal = entry.provenance["ordinal"]
        case, depth = divmod(ordinal, TESTS_PER_CASE)
        tracked = case in self.slots
        if tracked:
            trace.mark("candidate.request")
        if self.pool is not None and self.pool.tasks:
            self._collect()
        eligible = (tracked and session is self.session and self.anchor is not None
                    and self.tip == (ordinal-1, entry.provenance["previous"]) and not entry.steps
                    and entry.resumed_manifest_sha256 is None and max_steps >= 100
                    and max_seconds > 0 and monotonic() < self.deadline)
        after_wait = (eligible and ordinal not in self.ready
                      and self._wait_for(ordinal, depth, max_seconds - (monotonic() - started)))
        digest = self.ready.pop(ordinal, None)
        if tracked:
            # Retain lower depths only if they are needed for a future point in this row.
            self.pool.passed.value = max(self.pool.passed.value, ordinal)
        if not eligible or digest is None:
            if tracked:
                self.counts["unavailableTests"] += 1
                reason = "unavailable_at_request" if eligible else "ineligible_foreground"
                fallback_start = monotonic()
                with trace.span("candidate.fallback", process_cpu=True, reason=reason):
                    result = self._ordinary(session, entry,
                        max(0., max_seconds - (fallback_start - started)), max_steps)
                elapsed = monotonic() - fallback_start
                if eligible:
                    prior = self.fallback_seconds if self.fallback_seconds is not None else elapsed
                    self.fallback_seconds = .7 * prior + .3 * elapsed
                return result
            return self._ordinary(session, entry, max_seconds, max_steps)
        trace.mark("candidate.retrieve")
        diag = _statistics()
        try:
            import numpy as np
            import scipy

            if (session.terminal_fingerprints(Path(self.anchor["report"]), self.anchor_directory)
                    != self.anchor_fingerprints):
                raise eq._Rejected("published prefetch anchor files changed")
            deadline = min(self.deadline, started+min(max_seconds, 20.))
            eq._check_deadline(deadline)
            with ExitStack() as lifetime:
                bulk, arguments, force = eq._bind_static(session, entry, np, diag, deadline, lifetime)
                actual = eq._coefficient_digest(force)
                if actual != digest or not any(force.config.loads[2:4]):
                    raise eq._Rejected("worker equation differs from the true tangential target")
                slot = self.slots[case]*TESTS_PER_CASE+depth
                x = np.frombuffer(self.shared.buf, dtype=np.float64, count=3*self.nodes,
                                  offset=slot*3*self.nodes*8).copy()
                if not np.all(np.isfinite(x)):
                    raise eq._Rejected("worker position is not finite")
                f = force(x)
                diag["staticResidualN"] = eq._merit(np, f)
                if diag["staticResidualN"] > force.config.threshold:
                    raise eq._Rejected("worker position exceeds fresh target residual")
                diag.update(staticCoefficientsSha256=actual, newtonSeconds=monotonic()-started,
                            numpyVersion=np.__version__, scipyVersion=scipy.__version__,
                            prefetchAnchorOrdinal=0, prefetchAnchorReportSha256=self.anchor["reportSha256"])
                gate = monotonic()
                try:
                    proposal, progress = eq._confirm(session, entry, bulk, arguments, force, x, f, diag,
                                                     basis="prefetched_independent_static")
                finally:
                    diag["nativeGateSeconds"] = monotonic()-gate
            diag.update(selected="equilibrium", candidateBasis="prefetched_independent_static",
                        reason="native C trial converged", elapsedSeconds=monotonic()-started)
            self.counts["acceptedTests"] += 1
            if after_wait:
                self.counts["acceptedAfterWait"] += 1
            trace.mark("candidate.accept", native_steps=diag["pilotSteps"])
            return eq.EquilibriumAttempt(proposal, progress, diag)
        except _OPTIONAL_FAILURES as error:
            self.counts["rejectedTests"] += 1
            spent = monotonic()-started
            with trace.span("candidate.fallback", process_cpu=True, reason=str(error)):
                result = self._ordinary(session, entry, max(0., min(max_seconds-spent, self.deadline-monotonic())),
                                        max(0, max_steps-diag["pilotSteps"]))
            result.diagnostics.update(prefetchRejection=str(error), prefetchRejectedSeconds=spent)
            result.diagnostics["pilotSteps"] += diag["pilotSteps"]
            result.diagnostics["forceCalls"] += diag["forceCalls"]
            result.diagnostics["nativeGateSeconds"] += diag["nativeGateSeconds"]
            result.diagnostics["elapsedSeconds"] += spent
            return result
