"""Optional fixed-control Patch continuation with independently confirmed C endpoints.

An approximate tangent and a position are process-local proposals. The physical
residual, mutable workspaces, controller, rotations and final 100-step C trial
always belong to the current admitted test. An unsuccessful attempt returns
ordinary-reference selection without mutating that test.
"""

from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
from inspect import signature
import math
from time import monotonic
import weakref

from tyres.reconstruction.qsa_patch_warm_start_v1 import positions_sha256
from tyres.tools import tyre_build_patch_equilibrium as eq


@dataclass(frozen=True)
class _Condition:
    plane: float
    normal: tuple
    applied: tuple
    pressure: float
    temperature: float
    omega: float

    @classmethod
    def from_target(cls, force, entry):
        c = force.config
        return cls(
            c.plane_offset,
            tuple(c.normal),
            tuple(c.loads[2:4]),
            c.inner_pressure,
            entry.settings["carcass_temperature_k"],
            c.loads[0],
        )

    def distance(self, other, spacing):
        def relative(a, b):
            return abs(a - b) / max(1.0, abs(a), abs(b))

        # Prefer the same prescribed load. Plane position is the leading
        # estimator of contact-set changes when the normal is unchanged.
        return (
            self.normal != other.normal,
            self.applied != other.applied,
            sum(relative(a, b) for a, b in zip(self.applied, other.applied)),
            abs(self.plane - other.plane) / spacing,
            relative(self.pressure, other.pressure)
            + relative(self.temperature, other.temperature)
            + relative(self.omega, other.omega),
        )


@dataclass(frozen=True)
class _Inverse:
    graph: object
    factor: object
    condition: _Condition
    ordinal: int

    def apply(self, vector):
        permutation = self.graph.permutation
        direction = vector.copy()
        direction[permutation] = self.factor.solve(vector[permutation])
        return direction


@dataclass(frozen=True)
class _Point:
    condition: _Condition
    ordinal: int
    positions: object
    equation: str
    link: dict


def _krylov(force, inverse, gmres, operator, deadline):
    """Right-preconditioned Newton using the actual target residual for each Jv."""
    np = force.np
    x = force.start.copy()
    residual = force(x)
    trace = []
    for _ in range(12):
        eq._check_deadline(deadline)
        error = eq._merit(np, residual)
        if error <= 0.8 * force.config.threshold:
            return x, residual, trace

        def product(vector):
            eq._check_deadline(deadline)
            direction = inverse.apply(vector)
            maximum = float(np.max(np.abs(direction)))
            if maximum == 0.0:
                return np.zeros_like(direction)
            h = force.difference_step / maximum
            return (force(x + h * direction) - residual) / h

        matrix = operator((x.size, x.size), matvec=product, dtype=np.float64)
        inner = []
        correction, info = gmres(
            matrix,
            -residual,
            rtol=0.1,
            atol=0.0,
            restart=20,
            maxiter=1,
            callback=inner.append,
            callback_type="pr_norm",
        )
        if info < 0:
            raise eq._Rejected("target Krylov linear solve failed")
        direction = inverse.apply(correction)
        maximum = float(np.max(np.abs(direction)))
        if not math.isfinite(maximum) or maximum == 0.0:
            raise eq._Rejected("unusable target Krylov direction")
        weight = min(1.0, 0.6 * force.mesh_spacing / maximum)
        merit = eq._square_norm(np, residual)
        for _ in range(9):
            eq._check_deadline(deadline)
            trial = x + weight * direction
            following = force(trial)
            if eq._square_norm(np, following) < merit:
                break
            weight *= 0.5
        else:
            raise eq._Rejected("target Krylov line search failed")
        trace.append(len(inner))
        x, residual = trial, following
    if eq._merit(np, residual) <= force.config.threshold:
        return x, residual, trace
    raise eq._Rejected("target Krylov iteration budget reached")


def _tangent(force, graph, x, f, coo, splu):
    """Build and check a numerical tangent at the newly solved physical state."""
    np = force.np
    matrix = graph.tangent(force, x, f, coo)
    direction = np.random.default_rng(42).uniform(-1.0, 1.0, x.size)
    direction *= force.difference_step / np.max(np.abs(direction))
    actual = force(x + direction) - force(x - direction)
    delta = matrix @ (2 * direction) - actual
    error = math.sqrt(
        eq._square_norm(np, delta) / max(eq._square_norm(np, actual), 1.0e-300)
    )
    if not math.isfinite(error) or error > 1.0e-3:
        raise eq._Rejected("anchor tangent failed directional verification")
    p = graph.permutation
    eq._check_deadline(force.deadline)
    factor = splu(
        matrix[p, :][:, p].tocsc(),
        permc_spec="NATURAL",
        diag_pivot_thresh=0.0,
        options={"SymmetricMode": True},
    )
    force.diagnostics["factorizations"] += 1
    force.diagnostics["anchorDerivativeRelativeError"] = error
    return factor


def _structural_seed(force, entry):
    """Lift the admitted structural outer displacement to both source layers."""
    np, c = force.np, force.config
    fresh = np.array(entry.prepared.state.positions, dtype=float).reshape(
        c.S, c.L, c.N, 3
    )
    source = np.asarray(force.fast.inputs["outer_geometry"], dtype=float)[:, :2]
    profile = np.asarray(entry.sweep["outer_profile"], dtype=float)
    dx, dr = (profile - source).T
    # Use the source mesh's own directions and signed section-zero radii.
    radius = source[:, 1]
    if np.any(np.abs(radius) < 1.0e-12):
        return None
    directions = fresh[:, -1, :, 1:] / radius[None, :, None]
    fresh[:, :, :, 0] += dx
    fresh[:, :, :, 1:] += (dr[None, :, None] * directions)[:, None, :, :]
    return fresh.ravel()


class PatchContinuationSolver:
    """Single-owner, bounded inverse/coordinate cache for an admitted chronological chain."""

    _position_bytes = 48 * 1024**2
    _factor_bytes = 384 * 1024**2

    def __init__(self, *, include_tangential=True):
        if type(include_tangential) is not bool:
            raise ValueError("include_tangential must be true or false")
        self.include_tangential = include_tangential
        self._owner = self._tip = None
        self._clear()

    def _clear(self):
        self._points = []
        self._inverses = []
        self._graphs = {}
        self._pending = None
        self._topology = None

    def _chain(self, session, ordinal, previous):
        if (
            self._owner is None
            or self._owner() is not session
            or self._tip != (ordinal - 1, previous)
        ):
            self._clear()
            self._owner = weakref.ref(session)
            self._tip = (ordinal - 1, previous)

    def remember_terminal(self, session, path, report, report_sha):
        ordinal, previous = report["ordinal"], report["provenance"]["previous"]
        self._chain(session, ordinal, previous)
        pending, self._pending = self._pending, None
        link = dict(
            report=str(path),
            reportSha256=report_sha,
            manifestSha256=report["checkpointManifestSha256"],
        )
        self._tip = (ordinal, link)
        diag = report.get("equilibrium", {})
        if (
            pending is None
            or pending[0] != ordinal
            or not report.get("complete")
            or report["provenance"].get("positionBranch")
            != "certified_patch_equilibrium"
            or report["provenance"].get("selectedPositionsSha256") != pending[1]
            or diag.get("method") != "fixed_control_patch_continuation_v1"
            or diag.get("selected") != "equilibrium"
            or report["patchSteps"] != 100
        ):
            return
        _, _, condition, positions, digest, inverse = pending
        self._points.append(_Point(condition, ordinal, positions, digest, link))
        while (
            self._points
            and sum(p.positions.nbytes for p in self._points) > self._position_bytes
        ):
            self._points.pop(0)
        if inverse is not None:
            self._inverses.append(inverse)
            # SuperLU stores float64 values and integer index/permutation arrays.
            while self._inverses and (
                len(self._inverses) > 2
                or sum(16 * i.factor.nnz for i in self._inverses) > self._factor_bytes
            ):
                self._inverses.pop(0)

    def _geometry(self, session, entry, force, condition, digest):
        np, diag = force.np, force.diagnostics
        x = force.start
        residual = force(x)
        minimum = eq._square_norm(np, residual)
        best = "admitted"
        nearest = None
        if self._points:
            nearest = min(
                self._points,
                key=lambda point: (
                    point.equation != digest,
                    condition.distance(point.condition, force.mesh_spacing),
                    -point.ordinal,
                ),
            )
            options = [(nearest.positions, "published")]
        else:
            options = [(_structural_seed(force, entry), "structural_profile")]
        for candidate, source in options:
            if candidate is None or np.array_equal(candidate, x):
                continue
            trial = force(candidate)
            norm = eq._square_norm(np, trial)
            if math.isfinite(norm) and norm < minimum:
                x, residual, minimum, best = candidate, trial, norm, source
        if best == "published":
            # The cache only contains endpoints this instance just published.
            # Its own exact grid, predecessor and immutable writer receipt bind
            # those coordinates; recheck the selected report on disk as well.
            session.terminal(nearest.link["report"], expected_link=nearest.link)
            diag["positionSourceOrdinal"] = nearest.ordinal
            diag["positionSourceReportSha256"] = nearest.link["reportSha256"]
        diag["positionSource"] = best
        return x, residual, nearest

    def try_candidate(self, session, entry, *, max_seconds, max_steps):
        start = monotonic()
        diag = dict(
            method="fixed_control_patch_continuation_v1",
            selected="reference",
            forceCalls=0,
            factorizations=0,
            iterations=0,
            pilotSteps=0,
            newtonSeconds=0.0,
            nativeGateSeconds=0.0,
        )
        bundle = progress = None
        self._pending = None
        try:
            if entry.steps or entry.resumed_manifest_sha256 is not None:
                raise eq._Rejected("candidate requires a fresh test")
            if type(max_steps) is not int or max_steps < 100:
                raise eq._Rejected("fewer than 100 native steps available")
            if (
                type(max_seconds) not in (int, float)
                or not math.isfinite(max_seconds)
                or max_seconds <= 0.0
            ):
                raise eq._Rejected("no finite positive wall budget")
            deadline = start + min(max_seconds, 20.0)
            inputs = entry.prepared.assembly_inputs
            eq._MeshGraph.check_capacity(
                inputs["sections"], inputs["layers"], len(inputs["inner_geometry"])
            )
            import numpy as np
            import scipy
            from scipy.sparse import coo_matrix
            from scipy.sparse.linalg import LinearOperator, gmres, splu

            diag.update(numpyVersion=np.__version__, scipyVersion=scipy.__version__)
            gmres_parameters = signature(gmres).parameters
            if not {"rtol", "callback_type"} <= gmres_parameters.keys():
                raise eq._Rejected("SciPy GMRES lacks the required tolerance or callback interface")
            ordinal = entry.provenance["ordinal"]
            self._chain(session, ordinal, entry.provenance["previous"])
            with ExitStack() as lifetime:
                eq._check_deadline(deadline)
                bulk, args, force = eq._bind_static(
                    session, entry, np, diag, deadline, lifetime
                )
                c = force.config
                if any(c.loads[2:4]) and not self.include_tangential:
                    raise eq._Rejected("prescribed loads disabled")
                condition = _Condition.from_target(force, entry)
                incidence = np.ctypeslib.as_array(c.indices, shape=(8 * c.cell_count,))
                topology = (c.S, c.L, c.N, hashlib.sha256(incidence).digest())
                if self._topology != topology:
                    self._clear()
                    eq._MeshGraph.verify_topology(np, c, incidence)
                    self._topology = topology
                if force.radius not in self._graphs:
                    self._graphs[force.radius] = eq._MeshGraph(
                        np, c.S, c.L, c.N, force.radius, deadline
                    )
                graph = self._graphs[force.radius]
                digest = eq._coefficient_digest(force)
                diag["staticCoefficientsSha256"] = digest
                if not any(c.loads[2:4]):
                    diag["unloadedEquationSha256"] = digest
                phase = monotonic()
                fresh_inverse = None
                try:
                    x, f, nearest = self._geometry(
                        session, entry, force, condition, digest
                    )
                    force.start = x
                    prior = min(
                        self._inverses,
                        key=lambda inv: condition.distance(
                            inv.condition, force.mesh_spacing
                        ),
                        default=None,
                    )
                    basis = "current_residual"
                    if eq._merit(np, f) > c.threshold:
                        solved = False
                        if prior is not None:
                            diag["factorSourceOrdinal"] = prior.ordinal
                            try:
                                x, f, it = eq._broyden(
                                    force,
                                    prior.graph,
                                    prior.factor,
                                    deadline=min(deadline, phase + 1.5),
                                    updates=28,
                                )
                                diag["iterations"] = it
                                basis = "shared_inverse_secant"
                                solved = True
                            except eq._Rejected as e:
                                diag["secantRejected"] = str(e)
                            if not solved:
                                try:
                                    x, f, trace = _krylov(
                                        force,
                                        prior,
                                        gmres,
                                        LinearOperator,
                                        min(deadline, monotonic() + 3.0),
                                    )
                                    diag["krylovIterations"] = trace
                                    diag["iterations"] = len(trace)
                                    basis = "shared_inverse_krylov"
                                    solved = True
                                except eq._Rejected as e:
                                    diag["krylovRejected"] = str(e)
                        if not solved:
                            # For a new prescribed load, a verified normal-state estimate
                            # at a nearby plane is a physical continuation starting point.
                            if (
                                any(c.loads[2:4])
                                and nearest is not None
                                and not any(nearest.condition.applied)
                            ):
                                session.terminal(
                                    nearest.link["report"], expected_link=nearest.link
                                )
                                diag["loadContinuation"] = dict(
                                    sourceOrdinal=nearest.ordinal
                                )
                                x, f, _ = eq._continue_tangential_load(
                                    force,
                                    graph,
                                    coo_matrix,
                                    splu,
                                    nearest.positions,
                                    diag,
                                )
                                basis = "prescribed_load_continuation"
                            else:
                                x, f, _ = eq._equilibrate(
                                    force, graph, coo_matrix, splu
                                )
                                basis = "fresh_target_tangent"
                        if prior is None or not solved:
                            # The final geometry (contact set included) supplies a better
                            # inverse across physical conditions than the initial iterate.
                            fresh_inverse = _Inverse(
                                graph,
                                _tangent(force, graph, x, force(x), coo_matrix, splu),
                                condition,
                                ordinal,
                            )
                    elif prior is None:
                        fresh_inverse = _Inverse(
                            graph,
                            _tangent(force, graph, x, force(x), coo_matrix, splu),
                            condition,
                            ordinal,
                        )
                    # Always restore target scratch at x after FD probes on the anchor.
                    f = force(x)
                    diag["staticResidualN"] = eq._merit(np, f)
                    if diag["staticResidualN"] > c.threshold:
                        raise eq._Rejected("fresh residual exceeds native threshold")
                finally:
                    diag["newtonSeconds"] = monotonic() - phase
                phase = monotonic()
                try:
                    proposed, finished = eq._confirm(
                        session, entry, bulk, args, force, x, f, diag
                    )
                finally:
                    diag["nativeGateSeconds"] = monotonic() - phase
                positions = (
                    np.ascontiguousarray(finished.state.positions, dtype=np.float64)
                    .ravel()
                    .copy()
                )
                positions.flags.writeable = False
                self._pending = (
                    ordinal,
                    positions_sha256(proposed.positions),
                    condition,
                    positions,
                    digest,
                    fresh_inverse,
                )
                bundle, progress = proposed, finished
                diag.update(
                    selected="equilibrium",
                    reason="native C trial converged",
                    candidateBasis=basis,
                )
        except (
            eq._Rejected,
            ImportError,
            OSError,
            ArithmeticError,
            ValueError,
            RuntimeError,
            MemoryError,
        ) as err:
            diag["reason"] = str(err) or type(err).__name__
        diag["elapsedSeconds"] = monotonic() - start
        return eq.EquilibriumAttempt(bundle, progress, diag)
