"""Optional full-mesh Patch equilibrium candidate for the fixed-control resident solver.

Call PatchEquilibriumSolver.try_candidate on a fresh PreparedContact. Only a
completed ordinary 100-step C trial is publishable. The caller retains its
original starting state, history and checkpoint policy on every rejection.
Numerical work uses only the proposed starting point and the admitted model.
"""

from __future__ import annotations

import ctypes as ct
from dataclasses import dataclass, replace
import hashlib
import math
from time import monotonic
import weakref

from tyres.reconstruction.qsa_patch_resident import DP, ResidentPatch
from tyres.reconstruction.qsa_patch_warm_start_v1 import positions_sha256


@dataclass(frozen=True)
class EquilibriumBundle:
    """Start of the successful native trial, before its 100 physical steps.

    positions (m), velocities (m/s) and forces (N) are tuples of XYZ triples.
    contact holds the node normal loads (N). rotations holds little-endian
    float64 values, nine per tetrahedron, in the native packed cell order.
    """

    positions: tuple
    velocities: tuple
    forces: tuple
    contact: tuple
    rotations: bytes


@dataclass(frozen=True)
class EquilibriumAttempt:
    bundle: EquilibriumBundle | None
    progress: object | None
    diagnostics: dict


class _Rejected(Exception):
    pass


def library_versions():
    import numpy as np
    import scipy

    return dict(numpy=np.__version__, scipy=scipy.__version__)


def _check_deadline(deadline):
    if monotonic() >= deadline:
        raise _Rejected("time budget reached")


def _native_pointer(values):
    return values.ctypes.data_as(DP)


class _StaticForces:
    """Private R1/Sport mesh storage. Every evaluation refreshes all rotations."""

    def __init__(self, np, config, fast, positions, diagnostics, deadline, workspace):
        self.np = np
        self.config = config
        self.fast = fast
        # Indexing obtains a private ctypes function object, so this binding
        # never changes the ABI declarations of other callers of the same DLL.
        try:
            self.force_fn = workspace.dll["rf2_qsa_fast_force"]
        except AttributeError:
            self.force_fn = fast.force_fn
            diagnostics["staticForceBackend"] = "FastQsaBackend"
        else:
            self.force_fn.argtypes = fast.force_fn.argtypes
            self.force_fn.restype = fast.force_fn.restype
            diagnostics["staticForceBackend"] = "workspace"
        self.start = np.ascontiguousarray(positions, dtype=np.float64).reshape(-1)
        self.zero_velocity = np.zeros_like(self.start)
        self.forces = np.empty_like(self.start)
        self.contact = np.empty(fast.count, dtype=np.float64)
        self.reciprocals = np.empty(8, dtype=np.float64)
        self.records = np.ctypeslib.as_array(fast.packed.records).copy()
        self.diagnostics = diagnostics
        self.deadline = deadline
        # The load-normalizing mass sums are constant as positions change.
        # Nonzero torque would also use geometric inertia sums from all nodes.
        if any(config.loads[7:10]):
            raise _Rejected("position-dependent global torque normalization")
        self.radius = 2 if config.loads[0] and config.loads[1] else 1

    def __call__(self, positions):
        _check_deadline(self.deadline)
        if self.diagnostics["forceCalls"] >= 768:
            raise _Rejected("force evaluation budget reached")
        self.diagnostics["forceCalls"] += 1
        c = self.config
        code = self.force_fn(
            c.N,
            c.L,
            c.S,
            _native_pointer(positions),
            _native_pointer(self.zero_velocity),
            c.m,
            c.g,
            c.cutoff,
            c.edge,
            c.fraction,
            c.loads,
            c.cell_count,
            c.indices,
            c.reference,
            c.scales,
            _native_pointer(self.records),
            c.maps,
            c.ends,
            c.links,
            c.anchor_targets,
            c.anchor_k,
            c.plane_k,
            c.normal,
            c.plane_offset,
            c.inner_pressure,
            c.outer_pressure,
            1,
            _native_pointer(self.forces),
            _native_pointer(self.contact),
            _native_pointer(self.reciprocals),
        )
        if code:
            raise _Rejected(f"native static force assembly failed ({code})")
        return self.forces.copy()


class _MeshGraph:
    """FD supports and separators for the periodic section/layer/profile mesh."""

    def __init__(self, np, sections, layers, profile, radius, deadline):
        dof = 3 * sections * layers * profile
        # Bound sparse-factor memory for this optional solver on admitted
        # two-layer meshes. Larger meshes use the ordinary resident backend.
        if layers != 2 or sections < 6 or profile < 2 or dof > 36000:
            raise _Rejected("mesh outside the qualified sparse factorization size")
        ids = np.arange(dof, dtype=np.int32).reshape(sections, layers, profile, 3)
        section_colors = []
        for s in range(sections):
            used = {
                c
                for j, c in enumerate(section_colors)
                if min(s - j, sections - (s - j)) <= 2 * radius
            }
            c = 0
            while c in used:
                c += 1
            section_colors.append(c)
        section_colors = np.asarray(section_colors)
        self.groups = []
        all_rows, all_cols = [], []
        for color in range(int(section_colors.max()) + 1):
            sector_ids = np.flatnonzero(section_colors == color)
            for offset in range(3):
                profiles = np.arange(offset, profile, 3)
                if not profiles.size:
                    continue
                si, ni = np.meshgrid(sector_ids, profiles, indexing="ij")
                si, ni = si.ravel(), ni.ravel()
                for layer in range(layers):
                    for axis in range(3):
                        _check_deadline(deadline)
                        columns = ids[si, layer, ni, axis]
                        rows, owners = [], []
                        for ds in range(-radius, radius + 1):
                            for dn in (-1, 0, 1):
                                valid = (ni + dn >= 0) & (ni + dn < profile)
                                ss = (si[valid] + ds) % sections
                                if abs(ds) > 1:
                                    # The ±2-section centrifugal stencil acts
                                    # on the matching layer, profile and axis.
                                    if dn:
                                        continue
                                    affected = ids[ss, layer, ni[valid], axis][:, None]
                                else:
                                    affected = ids[ss, :, ni[valid] + dn, :].reshape(
                                        -1, layers * 3
                                    )
                                rows.append(affected.ravel())
                                owners.append(
                                    np.repeat(columns[valid], affected.shape[1])
                                )
                        rows = np.concatenate(rows)
                        if np.unique(rows).size != rows.size:
                            raise _Rejected(
                                "overlapping derivative supports within a color"
                            )
                        self.groups.append((columns, rows))
                        all_rows.append(rows)
                        all_cols.append(np.concatenate(owners))
        self.rows = np.concatenate(all_rows)
        self.cols = np.concatenate(all_cols)

        # Cut the periodic seam first. Eliminate interiors before separators.
        # Two section rows separate the ±2 angular stencil where it is active.
        def order(box):
            ns, nn = box.shape[:2]
            if min(ns, nn) <= 1 or ns * nn <= 28:
                return box.ravel()
            if ns >= nn:
                mid = (ns - radius) // 2
                return np.concatenate(
                    (
                        order(box[:mid]),
                        order(box[mid + radius :]),
                        box[mid : mid + radius].ravel(),
                    )
                )
            mid = nn // 2
            return np.concatenate(
                (order(box[:, :mid]), order(box[:, mid + 1 :]), box[:, mid].ravel())
            )

        box = ids.transpose(0, 2, 1, 3)
        self.permutation = np.concatenate((order(box[radius:]), box[:radius].ravel()))

    def tangent(self, force, positions, residual, coo):
        np = force.np
        # Metres. Compare the first grouped derivative with an independent,
        # centered, ungrouped directional difference before using its factors.
        step = 1.0e-8
        values = np.empty(len(self.rows))
        cursor = 0
        for columns, rows in self.groups:
            trial = positions.copy()
            trial[columns] += step
            change = force(trial) - residual
            values[cursor : cursor + rows.size] = change[rows] / step
            cursor += rows.size
        size = len(positions)
        matrix = coo((values, (self.rows, self.cols)), shape=(size, size)).tocsc()
        matrix.eliminate_zeros()
        return matrix


def _square_norm(np, values):
    return float(np.sum(values * values))


def _merit(np, force):
    norms = np.sqrt(np.sum(force.reshape(-1, 3) ** 2, axis=1))
    value = float(norms.max() + norms.mean())
    if not math.isfinite(value):
        raise _Rejected("nonfinite force residual")
    return value


def _broyden(force, graph, factor, *, deadline, updates):
    """Apply a fixed sparse inverse plus bounded rank-one inverse secant updates."""
    np = force.np
    permutation = graph.permutation
    pairs = []

    def apply(residual):
        direction = np.empty_like(residual)
        direction[permutation] = factor.solve(residual[permutation])
        for correction, weight in pairs:
            direction += correction * np.sum(weight * residual)
        return direction

    x = force.start.copy()
    residual = force(x)
    inverse_residual = None
    for iteration in range(updates + 1):
        _check_deadline(deadline)
        merit = _merit(np, residual)
        if merit <= force.config.threshold:
            final = force(x)
            if _merit(np, final) <= force.config.threshold:
                return x, final, iteration
            raise _Rejected("fresh residual exceeds native threshold")
        if iteration == updates:
            break
        if inverse_residual is None:
            inverse_residual = apply(residual)
        direction = -inverse_residual
        maximum = float(np.max(np.abs(direction)))
        if not math.isfinite(maximum) or maximum == 0.0:
            raise _Rejected("unusable inverse secant direction")
        length = min(1.0, 0.0025 / maximum)
        norm = _square_norm(np, residual)
        for _ in range(9):
            trial = x + length * direction
            following = force(trial)
            if _square_norm(np, following) < norm:
                break
            length *= 0.5
        else:
            raise _Rejected("inverse secant line search failed")
        difference = following - residual
        denominator = _square_norm(np, difference)
        if not math.isfinite(denominator) or denominator <= 1.0e-30:
            raise _Rejected("degenerate inverse secant update")
        scaled = difference / denominator
        applied = apply(following)
        correction = trial - x - (applied - inverse_residual)
        inverse_residual = applied + correction * np.sum(scaled * following)
        pairs.append((correction, scaled))
        x, residual = trial, following
    raise _Rejected("inverse secant iteration budget reached")


def _coefficient_digest(force, *, strip_tangential_load=False):
    """Hash the actual static arrays of this binding, including material records.

    The plane height and its fixed-load application weights are test inputs.
    For admitted zero torque the patch weights affect the force offset only.
    Both the residual and its confirming ordinary trajectory use current inputs.
    """
    c, np = force.config, force.np
    digest = hashlib.sha256()
    loads = list(c.loads)
    if strip_tangential_load:
        loads[2:4] = (0.0, 0.0)
    scalars = (
        c.N,
        c.L,
        c.S,
        c.cell_count,
        *loads,
        *c.normal,
        c.cutoff,
        c.inner_pressure,
        c.outer_pressure,
        c.threshold,
    )
    digest.update(np.asarray(scalars, dtype="<f8").tobytes())
    nodes, cells = c.N * c.L * c.S, c.cell_count
    for field, size in (
        ("m", nodes),
        ("g", c.N),
        ("indices", 8 * cells),
        ("reference", 24 * cells),
        ("scales", cells),
        ("maps", 120 * cells),
        ("ends", 8),
        ("links", 32 * c.N),
        ("anchor_targets", 3 * nodes),
        ("anchor_k", c.N),
        ("plane_k", c.N),
    ):
        digest.update(np.ctypeslib.as_array(getattr(c, field), shape=(size,)))
    digest.update(force.records.reshape(-1, 23)[:, 9:].tobytes())
    return digest.hexdigest()


@dataclass(frozen=True)
class _AcceptedFactor:
    session: object
    digest: str
    case: int
    accepted: int
    anchor: int
    terminal_positions: str
    factor: object

    def allows(self, session, entry, digest):
        ordinal = entry.provenance["ordinal"]
        if (
            self.session() is not session
            or ordinal != self.accepted + 1
            or ordinal // 10 != self.case
            or self.digest != digest
        ):
            return False
        link = entry.provenance["previous"]
        if link is None:
            return False
        previous = session.terminal(link["report"], expected_link=link)
        return (
            previous.row[1]["provenance"]["positionBranch"]
            == "certified_patch_equilibrium"
            and self.terminal_positions == positions_sha256(previous.state["positions"])
        )


def _equilibrate(force, graph, coo, splu):
    np = force.np
    diag = force.diagnostics
    x = force.start.copy()
    residual = force(x)
    factor = None
    previous_step = 0.0
    for iteration in range(25):
        merit = _merit(np, residual)
        diag["staticResidualN"] = merit
        diag["iterations"] = iteration
        if merit <= force.config.threshold:
            # Line search and FD reuse scratch storage. Re-evaluate the exact
            # returned coordinates so forces, contact and rotation agree.
            residual = force(x)
            diag["staticResidualN"] = _merit(np, residual)
            if diag["staticResidualN"] > force.config.threshold:
                raise _Rejected("fresh residual exceeds native threshold")
            return x, residual, factor
        if iteration == 24:
            break
        if iteration % 6 == 0 or previous_step < 0.5:
            if diag["factorizations"] >= 7:
                raise _Rejected("tangent factorization budget reached")
            matrix = graph.tangent(force, x, residual, coo)
            if not diag["factorizations"]:
                direction = np.random.default_rng(42).uniform(-1.0, 1.0, x.size)
                direction *= 1.0e-8 / np.max(np.abs(direction))
                predicted = matrix @ (2 * direction)
                measured = force(x + direction) - force(x - direction)
                relative = math.sqrt(
                    _square_norm(np, predicted - measured)
                    / max(_square_norm(np, measured), 1.0e-300)
                )
                diag["directionalDerivativeRelativeError"] = relative
                if not math.isfinite(relative) or relative > 1.0e-3:
                    raise _Rejected(
                        "grouped derivative failed independent directional check"
                    )
            p = graph.permutation
            _check_deadline(force.deadline)
            try:
                factor = splu(
                    matrix[p, :][:, p].tocsc(),
                    permc_spec="NATURAL",
                    diag_pivot_thresh=0.0,
                    options={"SymmetricMode": True},
                )
            except RuntimeError as err:
                raise _Rejected("sparse tangent factorization failed") from err
            diag["factorizations"] += 1
            if not iteration:
                secant_start = monotonic()
                try:
                    x1, f1, steps = _broyden(
                        force,
                        graph,
                        factor,
                        deadline=min(force.deadline, secant_start + 1.15),
                        updates=28,
                    )
                    diag.update(
                        staticResidualN=_merit(np, f1),
                        iterations=steps,
                        freshSecant="accepted",
                    )
                    return x1, f1, factor
                except _Rejected as err:
                    diag["freshSecant"] = str(err)
                finally:
                    diag["freshSecantSeconds"] = monotonic() - secant_start
        _check_deadline(force.deadline)
        direction = np.empty_like(x)
        p = graph.permutation
        direction[p] = factor.solve(-residual[p])
        max_component = float(np.max(np.abs(direction)))
        if not math.isfinite(max_component) or max_component == 0.0:
            raise _Rejected("unusable Newton direction")
        length = min(1.0, 0.0015 / max_component)
        scale = _square_norm(np, residual)
        for _ in range(9):
            trial = x + length * direction
            next_residual = force(trial)
            if _square_norm(np, next_residual) < scale:
                x, residual, previous_step = trial, next_residual, length
                break
            length *= 0.5
        else:
            raise _Rejected("no decrease in the native static force norm")
    raise _Rejected("Newton iteration budget reached")


def _vectors(values):
    return tuple(map(tuple, values.reshape(-1, 3).tolist()))


def _continue_tangential_load(force, graph, coo, splu, mid_positions, diag):
    """Solve eight bounded static loads using one force/factor/deadline budget."""
    c, np = force.config, force.np
    target_x, target_z = c.loads[2:4]
    target_threshold, original_positions = c.threshold, force.start
    current = np.asarray(mid_positions, dtype=np.float64).ravel()
    previous = factor = None
    stages = diag["loadContinuation"]["stages"] = []
    try:
        for i in range(1, 9):
            _check_deadline(force.deadline)
            weight = i / 8.0
            c.loads[2], c.loads[3] = weight * target_x, weight * target_z
            c.threshold = target_threshold if i == 8 else max(0.12, target_threshold)
            force.start = (
                current if previous is None else current + (current - previous)
            )
            calls, facts, start = (
                diag["forceCalls"],
                diag["factorizations"],
                monotonic(),
            )
            stage = dict(loadFraction=weight, targetN=c.threshold, reused=False)
            stages.append(stage)
            try:
                if factor is not None:
                    try:
                        x, residual, updates = _broyden(
                            force,
                            graph,
                            factor,
                            deadline=min(force.deadline, start + 1.35),
                            updates=36,
                        )
                        stage.update(reused=True, secantIterations=updates)
                    except _Rejected as err:
                        stage["reuseRejected"] = str(err)
                if not stage["reused"]:
                    x, residual, rebuilt = _equilibrate(force, graph, coo, splu)
                    if rebuilt is not None:
                        factor = rebuilt
                stage["freshResidualN"] = _merit(np, residual)
                previous, current = current, x
            finally:
                stage.update(
                    forceCalls=diag["forceCalls"] - calls,
                    factorizations=diag["factorizations"] - facts,
                    seconds=monotonic() - start,
                )
    finally:
        c.loads[2], c.loads[3] = target_x, target_z
        c.threshold, force.start = target_threshold, original_positions
    residual = force(current)
    diag["staticResidualN"] = _merit(np, residual)
    if (
        not math.isfinite(diag["staticResidualN"])
        or diag["staticResidualN"] > target_threshold
    ):
        raise _Rejected("load continuation failed the fresh full-load residual")
    return current, residual, factor


def _confirm(session, entry, bulk, arguments, force, x, f, diag):
    proposed = EquilibriumBundle(
        _vectors(x),
        ((0.0, 0.0, 0.0),) * force.fast.count,
        _vectors(f),
        tuple(force.contact.tolist()),
        force.records.reshape(-1, 23)[:, :9].astype("<f8", copy=False).tobytes(),
    )
    _check_deadline(force.deadline)
    state = replace(
        entry.state,
        positions=proposed.positions,
        velocities=proposed.velocities,
        forces=proposed.forces,
    )
    trial_args = dict(arguments, state=state, contact=proposed.contact)
    # This packing belongs only to this trial. Native create validates and
    # copies all records before returning; restore its Python template even
    # on failure. Mutable force scratch is never the workspace output buffer.
    template = bulk.records
    try:
        bulk.records = type(template).from_buffer(force.records)
        trial = ResidentPatch(session.source.workspace, **trial_args)
    finally:
        bulk.records = template
    with trial:
        trial.set_worker_count(session.workers)
        _check_deadline(force.deadline)
        metric = trial.advance(100).completion
        diag["pilotSteps"] += trial.steps
        diag["nativeResidualN"] = metric.combined_error
        diag["nativeThresholdN"] = metric.threshold
        if (
            trial.steps != 100
            or not metric.complete
            or not math.isfinite(metric.combined_error)
            or metric.combined_error > metric.threshold
        ):
            raise _Rejected("ordinary 100-step native completion failed")
        # materialize copies the native rotations and constructs their Python
        # objects after a refresh. Also publish valid rotations if a native
        # implementation reports no refresh during its completion block.
        if not trial.refreshes:
            ct.memmove(template, trial.view.records, ct.sizeof(template))
            groups = force.fast._groups(state.bulk_groups, True)
            trial.state = replace(trial.state, bulk_groups=groups)
        finished = trial.materialize(stopped="converged_block")
        _check_deadline(force.deadline)
        return proposed, finished


class PatchEquilibriumSolver:
    """Single-session candidate; at most one authenticated ancestor LU is retained."""

    def __init__(self, *, include_tangential=False):
        self._graph_key = None
        self._graph = None
        self._accepted = None
        self._mid = self._tip = None
        if type(include_tangential) is not bool:
            raise ValueError("include_tangential must be true or false")
        self._include_tangential = include_tangential

    def remember_terminal(self, session, path, report, report_sha):
        """Track an uninterrupted chain of terminals admitted after publication."""
        ordinal = report["ordinal"]
        previous = report["provenance"]["previous"]
        link = dict(
            report=str(path),
            reportSha256=report_sha,
            manifestSha256=report["checkpointManifestSha256"],
        )
        if ordinal == 0:
            self._mid = self._tip = None
            if (
                previous is None
                and report.get("complete") is True
                and report["patchSteps"] == 100
                and report["provenance"].get("positionBranch")
                == "certified_patch_equilibrium"
                and report.get("equilibrium", {}).get("selected") == "equilibrium"
            ):
                self._mid = (weakref.ref(session), link)
        elif (
            self._mid is None
            or self._mid[0]() is not session
            or self._tip != (ordinal - 1, previous)
        ):
            self._mid = self._tip = None
        if self._mid is not None:
            self._tip = (ordinal, link)

    def _mid_positions(self, session, entry, force, diagnostics):
        ordinal = entry.provenance["ordinal"]
        if (
            ordinal not in (70, 80, 90, 100)
            or self._mid is None
            or self._mid[0]() is not session
            or self._tip != (ordinal - 1, entry.provenance["previous"])
        ):
            return None
        if bool(force.config.loads[2]) == bool(force.config.loads[3]) or any(
            force.config.loads[4:]
        ):
            return None
        link = self._mid[1]
        try:
            terminal = session.terminal(link["report"], expected_link=link)
        except (ValueError, FileNotFoundError):
            diagnostics["midSkipped"] = "MID publication could not be reauthenticated"
            return None
        saved = terminal.row[1]
        if (
            saved["planeOffsetM"] != force.config.plane_offset
            or saved["nominalDeflectionStepM"]
            != entry.sweep["nominal_deflection_step_m"]
            or saved["equilibrium"]["staticCoefficientsSha256"]
            != _coefficient_digest(force, strip_tangential_load=True)
        ):
            diagnostics["midSkipped"] = "MID geometry or fixed coefficients differ"
            return None
        diagnostics["loadContinuation"] = dict(
            midReportSha256=link["reportSha256"],
            midManifestSha256=link["manifestSha256"],
            midOrdinal=0,
        )
        return terminal.state["positions"]

    def try_candidate(self, session, entry, *, max_seconds, max_steps):
        """Try to certify a complete fresh patch test, leaving entry unchanged.

        max_steps is the remaining ordinary integration budget. At least 100
        steps are required. The wall budget covers binding, solving and the
        independent C check. A running native/SciPy call is checked on return.
        Diagnostic times use seconds and include unsuccessful candidate work.
        """
        start = monotonic()
        diag = dict(
            method="sparse_patch_equilibrium_reuse_v1",
            selected="reference",
            forceCalls=0,
            factorizations=0,
            iterations=0,
            pilotSteps=0,
            newtonSeconds=0.0,
            nativeGateSeconds=0.0,
        )
        bundle = progress = None
        prior, self._accepted = self._accepted, None
        try:
            if entry.steps or entry.resumed_manifest_sha256 is not None:
                raise _Rejected("candidate requires a fresh test")
            if entry.provenance["ordinal"] // 10 >= 7 and not self._include_tangential:
                raise _Rejected("tangential load cases use the reference start")
            if type(max_steps) is not int or max_steps < 100:
                raise _Rejected("fewer than 100 native steps available")
            if (
                type(max_seconds) not in (int, float)
                or not math.isfinite(max_seconds)
                or max_seconds <= 0.0
            ):
                raise _Rejected("no finite positive wall budget")
            deadline = start + min(max_seconds, 20.0)
            try:
                import numpy as np
                import scipy
                from scipy.sparse import coo_matrix
                from scipy.sparse.linalg import splu
            except (ImportError, OSError) as exc:
                raise _Rejected("NumPy/SciPy unavailable") from exc
            diag.update(numpyVersion=np.__version__, scipyVersion=scipy.__version__)
            _check_deadline(deadline)
            ordinal = entry.provenance["ordinal"]
            continuation_attempted = False
            # Rebind independent storage after a failed reused solve or pilot.
            # No counter, force, rotation or secant from a failed trial survives.
            while True:
                _check_deadline(deadline)
                if max_steps - diag["pilotSteps"] < 100:
                    raise _Rejected(
                        "remaining budget cannot confirm another native trial"
                    )
                bulk, arguments = session.native_arguments(entry)
                with ResidentPatch(session.source.workspace, **arguments) as pristine:
                    force = _StaticForces(
                        np,
                        pristine.config,
                        arguments["fast"],
                        entry.state.positions,
                        diag,
                        deadline,
                        session.source.workspace,
                    )
                digest = _coefficient_digest(force)
                diag["staticCoefficientsSha256"] = digest
                c = force.config
                key = (c.S, c.L, c.N, force.radius)
                if self._graph_key != key:
                    self._graph = _MeshGraph(np, *key, deadline)
                    self._graph_key = key
                reused = prior is not None and prior.allows(session, entry, digest)
                mid = (
                    None
                    if continuation_attempted or reused
                    else self._mid_positions(session, entry, force, diag)
                )
                try:
                    started = monotonic()
                    try:
                        if reused:
                            diag["reuseAnchorOrdinal"] = anchor = prior.anchor
                            factor = prior.factor
                            x, f, iterations = _broyden(
                                force,
                                self._graph,
                                factor,
                                deadline=min(deadline, started + 1.35),
                                updates=36,
                            )
                            diag.update(
                                iterations=iterations, staticResidualN=_merit(np, f)
                            )
                        else:
                            prior = None
                            anchor = ordinal
                            if mid is not None:
                                continuation_attempted = True
                                x, f, factor = _continue_tangential_load(
                                    force, self._graph, coo_matrix, splu, mid, diag
                                )
                            else:
                                x, f, factor = _equilibrate(
                                    force, self._graph, coo_matrix, splu
                                )
                    finally:
                        elapsed = monotonic() - started
                        diag["newtonSeconds"] += elapsed
                        if reused:
                            diag["reuseSeconds"] = elapsed
                    started = monotonic()
                    try:
                        proposal, finished = _confirm(
                            session, entry, bulk, arguments, force, x, f, diag
                        )
                    finally:
                        diag["nativeGateSeconds"] += monotonic() - started
                except _Rejected as err:
                    if mid is not None:
                        diag["loadContinuation"]["rejected"] = str(err)
                        continue
                    if not reused:
                        raise
                    diag["reuseRejected"] = str(err)
                    prior = factor = None
                    continue
                # Across both full Sport225 comparisons, a tangent two tests
                # behind always required a fresh factorization after its trial.
                if factor is not None and anchor == ordinal and ordinal % 10 != 9:
                    self._accepted = _AcceptedFactor(
                        weakref.ref(session),
                        digest,
                        ordinal // 10,
                        ordinal,
                        anchor,
                        positions_sha256(finished.state.positions),
                        factor,
                    )
                bundle, progress = proposal, finished
                diag.update(
                    selected="equilibrium",
                    reason="native C trial converged",
                    candidateBasis="mid_load_continuation"
                    if mid is not None
                    else "previous"
                    if reused
                    else "fresh",
                )
                break
        except (_Rejected, ValueError, ArithmeticError, MemoryError) as err:
            diag["reason"] = str(err) or type(err).__name__
        diag["elapsedSeconds"] = monotonic() - start
        return EquilibriumAttempt(bundle, progress, diag)
