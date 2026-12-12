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
import os
from pathlib import Path
from time import monotonic, monotonic_ns

from tyres.tools import tyre_build_patch_equilibrium as eq
from tyres.tools import tyre_build_timeline as trace
from tyres.tools.tyre_build_patch_observation import TESTS_PER_CASE
from tyres.reconstruction.qsa_patch_warm_start_v1 import positions_sha256


_BUFFER_BUDGET = 32 * 1024**2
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


def _solve_chain(session, case, seed, unloaded_hash, deadline, publish):
    with trace.span("worker.solver_imports", case=case):
        import numpy as np
        from scipy.sparse import coo_matrix
        from scipy.sparse.linalg import splu
        from tyres.tools.tyre_build_grid_patch_resident import PreparedContact

    graph = graph_key = previous = latest = None
    for depth in range(TESTS_PER_CASE):
        ordinal = case*TESTS_PER_CASE+depth
        with trace.test(ordinal, case, depth):
            if depth:
                trace.mark("candidate.release")
            with trace.span("background.candidate", process_cpu=True):
                started = monotonic()
                eq._check_deadline(deadline)
                prepared, settings, sweep = session._test_inputs(ordinal, session.source.base)
                entry = PreparedContact(prepared, settings, sweep, prepared.state, session.source.history,
                                        {}, {}, prepared.plane_magnitudes, 0, 0, None)
                stats = _statistics()
                with ExitStack() as lifetime:
                    _, _, force = eq._bind_static(session, entry, np, stats,
                                                  min(started+20., deadline), lifetime)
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


def _worker(structure, library, source_id, cases_slots, seed_bytes, unloaded_hash,
            shared, nodes, deadline, output, short_confirmation, trace_path):
    with trace.capture(trace_path, "background"):
        _run_worker(structure, library, source_id, cases_slots, seed_bytes, unloaded_hash,
                    shared, nodes, deadline, output, short_confirmation)


def _run_worker(structure, library, source_id, cases_slots, seed_bytes, unloaded_hash,
                shared, nodes, deadline, output, short_confirmation):
    # Set before numerical imports in this spawned worker, never in the caller.
    for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
        os.environ[name] = "1"
    try:
        with trace.span("worker.imports"):
            import numpy as np
            from tyres.tools.tyre_build_grid_patch_resident import ResidentGridPatch
        with trace.span("worker.resident_session"):
            resident = ResidentGridPatch(structure, library, workers=1, start_policy="equilibrium",
                                         short_patch_confirmation=short_confirmation)
        with resident as session:
            if _source_id(session) != source_id:
                raise ValueError("worker admission differs from the foreground source")
            seed = np.frombuffer(seed_bytes, dtype="<f8")
            rows = np.frombuffer(shared, dtype=np.float64).reshape(-1, 3*nodes)
            for case, slot in cases_slots:
                if monotonic() >= deadline:
                    break

                def publish(depth, x, digest, calls, factors, seconds):
                    # This row has exactly one writer and is never touched again
                    # after sending its completion notice over the private pipe.
                    rows[slot*TESTS_PER_CASE+depth] = x
                    trace.mark("candidate.ready", force_calls=calls, factorizations=factors)
                    output.send(("ready", case*TESTS_PER_CASE+depth, digest, calls, factors, seconds))

                try:
                    _solve_chain(session, case, seed, unloaded_hash, deadline, publish)
                except _OPTIONAL_FAILURES as error:
                    output.send(("rejected", case, str(error)[:200]))
    except Exception as error:
        # A deployment/import/process error in speculative work cannot fail the main solve.
        try:
            output.send(("failed", str(error)[:200]))
        except (OSError, EOFError):
            pass
    finally:
        output.close()


class UltraPatchPrefetch:
    """Context-managed optional acceleration for one canonical equilibrium session."""

    def __init__(self, session, structural_result, library, *, workers, deadline):
        self.session = session
        self.original = session.equilibrium
        self.structure, self.library = str(Path(structural_result).resolve()), str(Path(library).resolve())
        self.workers, self.deadline = workers, deadline
        self.tasks = []
        self.ready = {}
        self.slots = {}
        self.shared = self.pending_anchor = self.anchor = self.tip = None
        self.anchor_directory = self.anchor_fingerprints = None
        self.nodes = 0
        self.entered = self.started = False
        self.reason = ""
        self.errors = {}
        self.counts = dict(backgroundProcesses=0, workerForceCalls=0, workerFactorizations=0,
                           readyTests=0, acceptedTests=0, rejectedTests=0, unavailableTests=0)

    def __enter__(self):
        if self.entered:
            raise RuntimeError("Patch prefetch context already entered")
        self.entered = True
        if self.original is None or self.session.start_policy != "equilibrium":
            self.reason = "requires_equilibrium_session"
        elif self.workers != self.session.workers or self.workers < 2:
            self.reason = "requires_spare_worker"
        elif not math.isfinite(self.deadline) or monotonic() >= self.deadline:
            self.reason = "no_wall_budget"
        else:
            self.session.equilibrium = self
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            self._stop()
        finally:
            if self.session.equilibrium is self:
                self.session.equilibrium = self.original
            self.entered = False

    def _stop(self):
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
        self.ready.clear()
        self.shared = None
        if self.started and self.session.workers != self.workers:
            self.session.set_workers(self.workers)

    def report(self):
        return dict(requested=True, enabled=self.started, fallbackReason=self.reason,
                    workersPerProcess=1 if self.started else 0, rejectedCases=dict(self.errors),
                    **self.counts)

    def _start(self, seed, unloaded_hash):
        from numpy import asarray

        cases = _cases(self.session)
        self.nodes = len(seed)
        processes = min(2, len(cases), self.workers-1)
        coordinates = len(cases)*TESTS_PER_CASE*3*self.nodes
        if not processes or coordinates*8 > _BUFFER_BUDGET:
            self.reason = "no_eligible_target_or_buffer_budget"
            return
        seed_bytes = asarray(seed, dtype="<f8").reshape(3*self.nodes).tobytes()
        ctx = multiprocessing.get_context("spawn")
        self.shared = ctx.RawArray("d", coordinates)
        groups = list(zip(cases, range(len(cases)), strict=True))
        self.slots = dict(groups)
        self.started = True
        self.session.set_workers(self.workers-processes)
        source_id = _source_id(self.session)
        for case in cases:
            trace.mark("candidate.release", ordinal=case*TESTS_PER_CASE, case=case, depth=0)
        for lane in range(processes):
            pipe, output = ctx.Pipe(duplex=False)
            process = ctx.Process(target=_worker, daemon=True,
                args=(self.structure, self.library, source_id, groups[lane::processes],
                      seed_bytes, unloaded_hash, self.shared, self.nodes, self.deadline, output,
                      "shortPatchConfirmation" in self.session.source.identity, trace.directory()))
            try:
                with trace.span("worker.spawn", lane=lane):
                    process.start()
            except BaseException:
                pipe.close()
                process.close()
                raise
            finally:
                output.close()
            self.tasks.append((process, pipe))
            self.counts["backgroundProcesses"] += 1

    def _collect(self):
        for process, pipe in self.tasks:
            if pipe.closed:
                continue
            try:
                while pipe.poll():
                    msg = pipe.recv()
                    if msg[0] == "ready":
                        _, ordinal, digest, calls, factors, _ = msg
                        case, depth = divmod(ordinal, TESTS_PER_CASE)
                        trace.mark("candidate.collected", ordinal=ordinal, case=case, depth=depth,
                                   worker_pid=process.pid)
                        self.ready[ordinal] = digest
                        self.counts["readyTests"] += 1
                        self.counts["workerForceCalls"] += calls
                        self.counts["workerFactorizations"] += factors
                    elif msg[0] == "rejected":
                        self.errors[str(msg[1])] = msg[2]
                    elif msg[0] == "failed":
                        self.errors[str(process.name)] = msg[1]
            except (OSError, EOFError):
                pipe.close()
            if process.exitcode not in (0, None):
                self.errors[str(process.name)] = f"worker exited {process.exitcode}"
        if self.tasks:
            active = sum(process.is_alive() for process, _ in self.tasks)
            if self.session.workers != self.workers-active:
                self.session.set_workers(self.workers-active)
            trace.resources(foreground_workers=self.session.workers, background_workers=active)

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
        if (self.started or self.reason or ordinal != 0 or marker is None or session is not self.session
                or previous is not None or not report["complete"]
                or report["provenance"].get("positionBranch") != "certified_patch_equilibrium"
                or report["provenance"].get("selectedPositionsSha256") != marker):
            return
        stats = report.get("equilibrium") or {}
        if (stats.get("selected") != "equilibrium" or not stats.get("unloadedEquationSha256")
                or report.get("patchSteps") != 100 or stats.get("pilotSteps", 0) < 100):
            return
        try:
            eq._check_deadline(self.deadline)
            terminal = session.terminal(path, expected_link=link)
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
        return attempt

    def try_candidate(self, session, entry, *, max_seconds, max_steps):
        started = monotonic()
        ordinal = entry.provenance["ordinal"]
        case, depth = divmod(ordinal, TESTS_PER_CASE)
        tracked = case in self.slots
        if tracked:
            trace.mark("candidate.request")
        if self.tasks:
            self._collect()
        digest = self.ready.pop(ordinal, None)
        if (digest is None or session is not self.session or self.anchor is None
                or self.tip != (ordinal-1, entry.provenance["previous"]) or entry.steps
                or entry.resumed_manifest_sha256 is not None or max_steps < 100
                or max_seconds <= 0 or monotonic() >= self.deadline):
            if tracked:
                self.counts["unavailableTests"] += 1
                reason = "unavailable_at_request" if digest is None else "ineligible_foreground"
                with trace.span("candidate.fallback", process_cpu=True, reason=reason):
                    return self._ordinary(session, entry, max_seconds, max_steps)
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
                x = np.frombuffer(self.shared, dtype=np.float64, count=3*self.nodes,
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
