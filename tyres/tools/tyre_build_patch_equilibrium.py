"""Optional full-mesh Patch equilibrium candidate for the fixed-control resident solver.

Call PatchEquilibriumSolver.try_candidate on a fresh PreparedContact. Only a
completed ordinary 100-step C trial is publishable. The caller retains its
original starting state, history and checkpoint policy on every rejection.
Numerical work uses only the proposed starting point and the admitted model.
"""

from __future__ import annotations

import ctypes as ct
from contextlib import ExitStack
from dataclasses import dataclass, replace
import hashlib
import math
from time import monotonic
import weakref

from tyres.reconstruction.qsa_patch_resident import DP, ResidentPatch
from tyres.reconstruction.qsa_patch_warm_start_v1 import positions_sha256
from tyres.tools import tyre_build_timeline as trace
from tyres.tools.tyre_build_backend import sha
from tyres.tools.tyre_build_patch_observation import TESTS_PER_CASE
from tyres.tools.tyre_build_patch_reuse import PublishedEquilibria
from tyres.tools.tyre_build_patch_static import static_library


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


def library_versions(*, workspace=None, enable_analytical=False):
    from importlib import import_module
    versions = {}
    for package in ("numpy", "scipy"):
        try:
            versions[package] = import_module(package).__version__
        except (ImportError, OSError, ValueError):
            versions[package] = None
    if None in versions.values():
        return versions
    static = static_library(workspace) if workspace is not None else None
    if static is not None:
        versions.update(staticLibrarySha256=static.binary_sha256,
                        staticManifestSha256=static.manifest_sha256)
    if workspace is not None and enable_analytical:
        from tyres.tools.tyre_build_patch_tangent import tangent_library

        tangent = tangent_library(workspace)
        workspace.equilibrium_tangent = tangent
        if tangent is not None:
            versions.update(tangentLibrarySha256=tangent.binary_sha256,
                            tangentManifestSha256=tangent.manifest_sha256)
    return versions


def _check_deadline(deadline):
    if monotonic() >= deadline:
        raise _Rejected("time budget reached")


def _native_pointer(values):
    return values.ctypes.data_as(DP)


class _StaticForces:
    """Private static mesh storage. Every evaluation refreshes all rotations."""

    def __init__(self, np, config, fast, positions, diagnostics, deadline, workspace, *, prepared=None):
        self.np = np
        self.config = config
        self.fast = fast
        self.static = prepared
        self.analytical = getattr(workspace, "equilibrium_tangent", None)
        self.analytical_error = None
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
        profile = np.asarray(fast.inputs["outer_geometry"], dtype=np.float64)
        distances = np.linalg.norm(np.diff(profile[:, :2], axis=0), axis=1)
        circumferential_edge = 2.0 * math.sin(math.pi / config.S) * np.median(np.abs(profile[:, 1]))
        self.mesh_spacing = min(float(np.median(distances)), float(circumferential_edge))
        if not math.isfinite(self.mesh_spacing) or self.mesh_spacing <= 0.:
            raise _Rejected("sparse tangent requires a positive representative mesh spacing")
        self.difference_step = 2.0 * math.sqrt(np.finfo(np.float64).eps) * max(
            self.mesh_spacing, float(np.max(np.abs(self.start))))
        if prepared is None:
            self.zero_velocity = np.zeros_like(self.start)
            self.forces = np.empty_like(self.start)
            self.contact = np.empty(fast.count, dtype=np.float64)
            self.reciprocals = np.empty(8, dtype=np.float64)
            self.records = np.ctypeslib.as_array(fast.packed.records).copy()
        else:
            view = prepared.view
            self.records = np.ctypeslib.as_array(view.records, shape=(230*view.cell_count,))
            self.forces = np.ctypeslib.as_array(view.forces, shape=(3*view.count,))
            self.contact = np.ctypeslib.as_array(view.contact, shape=(view.count,))
            diagnostics["staticForceBackend"] = "prepared_workspace"
        self.diagnostics = diagnostics
        self.deadline = deadline
        self.obsolete = None
        # The load-normalizing mass sums are constant as positions change.
        # Nonzero torque would also use geometric inertia sums from all nodes.
        if any(config.loads[7:10]):
            raise _Rejected("position-dependent global torque normalization")
        self.radius = 2 if config.loads[0] and config.loads[1] else 1

    @trace.traced("static.force")
    def __call__(self, positions):
        _check_deadline(self.deadline)
        if self.obsolete is not None and self.obsolete():
            raise _Rejected("speculative row has no remaining foreground requests")
        if self.diagnostics["forceCalls"] >= 768:
            raise _Rejected("force evaluation budget reached")
        self.diagnostics["forceCalls"] += 1
        c = self.config
        if self.static is not None:
            code = self.static.library.dll.rf2_patch_static_force(
                self.static.handle, self.fast.count, _native_pointer(positions), c.loads)
            if code:
                raise _Rejected(f"native prepared static force assembly failed ({code})")
            return self.forces.copy()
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

    @staticmethod
    def verify_topology(np, config, indices):
        """Check the actual hexahedral incidence before assuming this stencil."""
        n, layers, sections = config.N, config.L, config.S
        if layers != 2 or config.cell_count != sections*(n-1):
            raise _Rejected("sparse tangent requires a complete two-layer periodic cell mesh")
        cells = indices.reshape(-1, 8)
        section = (cells // (n*layers)).astype(np.int64)
        profile = (cells % n).astype(np.int64)
        layer = (cells // n) % layers
        low_profile = profile.min(axis=1)
        low_section = section.min(axis=1)
        crosses_seam = (low_section == 0) & (section.max(axis=1) == sections-1)
        low_section[crosses_seam] = sections-1
        ds = (section-low_section[:,None]) % sections
        dn = profile-low_profile[:,None]
        corners = ds*4 + layer*2 + dn
        if (np.max(ds) > 1 or np.max(dn) > 1 or
                not np.all(np.sort(corners, axis=1) == np.arange(8)) or
                np.unique(low_section*(n-1) + low_profile).size != config.cell_count):
            raise _Rejected("actual bulk cells do not have the periodic local derivative support")


    @staticmethod
    def check_capacity(sections, layers, profile):
        dof = 3 * sections * layers * profile
        # A frontal-storage estimate bounds the optional sparse solve. Wider
        # profiles and sections naturally require larger separators. The
        # ordinary native solver has no dependency on this estimate.
        storage_estimate = dof * min(sections, profile) * layers * 3 * 24
        if layers != 2 or sections < 6 or profile < 2 or storage_estimate > 512*1024**2:
            raise _Rejected("periodic two-layer mesh or sparse storage budget exceeded")

    @trace.traced("static.symbolic_graph")
    def __init__(self, np, sections, layers, profile, radius, deadline):
        dof = 3 * sections * layers * profile
        self.check_capacity(sections, layers, profile)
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

    @trace.traced("static.tangent")
    def tangent(self, force, positions, residual, coo):
        np = force.np
        force.analytical_error = None
        if force.analytical is not None:
            from tyres.tools.tyre_build_patch_tangent import analytical_tangent

            matrix = analytical_tangent(force.analytical, force, positions, residual)
            if matrix is not None:
                error = _directional_error(force, positions, matrix)
                if math.isfinite(error) and error <= 1.0e-3:
                    force.analytical_error = error
                    stats = force.diagnostics
                    stats["analyticalTangents"] = stats.get("analyticalTangents", 0) + 1
                    stats["latestAnalyticalDerivativeRelativeError"] = error
                    return matrix
            stats = force.diagnostics
            stats["analyticalTangentFallbacks"] = stats.get("analyticalTangentFallbacks", 0) + 1
        # Metres. Compare the first grouped derivative with an independent,
        # centered, ungrouped directional difference before using its factors.
        step = force.difference_step
        values = np.empty(len(self.rows))
        cursor = 0
        for columns, rows in self.groups:
            trial = positions.copy()
            trial[columns] += step
            change = force(trial) - residual
            values[cursor : cursor + rows.size] = change[rows] / step
            cursor += rows.size
        size = len(positions)
        with trace.span("static.csc"):
            matrix = coo((values, (self.rows, self.cols)), shape=(size, size)).tocsc()
        matrix.eliminate_zeros()
        return matrix


def _square_norm(np, values):
    return float(np.sum(values * values))


@trace.traced("static.directional_check")
def _directional_error(force, positions, matrix):
    np = force.np
    direction = np.random.default_rng(42).uniform(-1.0, 1.0, positions.size)
    direction *= force.difference_step / np.max(np.abs(direction))
    predicted = matrix @ (2 * direction)
    measured = force(positions + direction) - force(positions - direction)
    return math.sqrt(_square_norm(np, predicted - measured) / max(_square_norm(np, measured), 1.0e-300))


def _merit(np, force):
    norms = np.sqrt(np.sum(force.reshape(-1, 3) ** 2, axis=1))
    value = float(norms.max() + norms.mean())
    if not math.isfinite(value):
        raise _Rejected("nonfinite force residual")
    return value


@trace.traced("static.broyden")
def _broyden(force, graph, factor, *, deadline, updates):
    """Apply a fixed sparse inverse plus bounded rank-one inverse secant updates."""
    np = force.np
    permutation = graph.permutation
    pairs = []

    def apply(residual):
        direction = np.empty_like(residual)
        with trace.span("static.triangular_solve"):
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
        length = min(1.0, 0.4 * force.mesh_spacing / maximum)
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


@trace.traced("static.equation_hash")
def _coefficient_digest(force, *, strip_tangential_load=False):
    """Hash the actual static arrays of this binding, including material records.

    A position or inverse may only be reused for identical cells, materials,
    supports, pressure, angular speed, plane and applied loads. The optional
    prescribed-load continuation compares the exact unloaded equations.
    """
    c, np = force.config, force.np
    digest = hashlib.sha256()
    loads = list(c.loads)
    edge, fraction = c.edge, c.fraction
    if strip_tangential_load:
        loads[2:4] = (0.0, 0.0)
        # The sector weights distribute only the prescribed X/Z forces.
        # Keep the actual weights in every full-equation and factor key.
        edge, fraction = 0, 0.0
    scalars = (
        c.N,
        c.L,
        c.S,
        c.cell_count,
        *loads,
        *c.normal,
        c.cutoff,
        c.plane_offset,
        edge,
        fraction,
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
    accepted: int
    anchor: int
    terminal_positions: str
    factor: object

    def allows(self, session, entry, digest):
        ordinal = entry.provenance["ordinal"]
        if (
            self.session() is not session
            or ordinal != self.accepted + 1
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


@trace.traced("static.newton")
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
                relative = force.analytical_error
                if relative is None:
                    relative = _directional_error(force, x, matrix)
                diag["directionalDerivativeRelativeError"] = relative
                if not math.isfinite(relative) or relative > 1.0e-3:
                    raise _Rejected(
                        "grouped derivative failed independent directional check"
                    )
            p = graph.permutation
            _check_deadline(force.deadline)
            try:
                with trace.span("static.permute_csc"):
                    ordered = matrix[p, :][:, p].tocsc()
                with trace.span("static.sparse_lu"):
                    factor = splu(
                        ordered,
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
        with trace.span("static.triangular_solve"):
            direction[p] = factor.solve(-residual[p])
        max_component = float(np.max(np.abs(direction)))
        if not math.isfinite(max_component) or max_component == 0.0:
            raise _Rejected("unusable Newton direction")
        length = min(1.0, 0.25 * force.mesh_spacing / max_component)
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


@trace.traced("static.load_continuation")
def _continue_tangential_load(force, graph, coo, splu, unloaded_positions, diag):
    """Solve eight bounded static loads using one force/factor/deadline budget."""
    c, np = force.config, force.np
    target_x, target_z = c.loads[2:4]
    target_threshold, original_positions = c.threshold, force.start
    current = np.asarray(unloaded_positions, dtype=np.float64).ravel()
    previous = factor = None
    stages = diag["loadContinuation"]["stages"] = []
    try:
        for i in range(1, 9):
            _check_deadline(force.deadline)
            weight = i / 8.0
            c.loads[2], c.loads[3] = weight * target_x, weight * target_z
            c.threshold = target_threshold if i == 8 else 5.0 * target_threshold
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
            with trace.span("static.load_stage", fraction=weight):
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


@trace.traced("static.workspace")
def _bind_static(session, entry, np, diagnostics, deadline, resources):
    with trace.span("native.binding"):
        bulk, arguments = session.native_arguments(entry)
    core = session.source.workspace
    static = static_library(core)
    workspace = resources.enter_context(ResidentPatch(static or core, **arguments))
    if static is not None:
        workspace.set_worker_count(session.workers)
    force = _StaticForces(np, workspace.config, arguments["fast"], entry.state.positions,
                          diagnostics, deadline, core, prepared=workspace if static is not None else None)
    return bulk, arguments, force


def _proposal_vectors(force, x, f):
    """Snapshot exact native doubles for both the public tuple bundle and native create."""
    from struct import iter_unpack

    np, count = force.np, force.fast.count
    if any(type(a) is not np.ndarray or a.dtype != np.dtype("=f8")
           or a.shape not in ((3 * count,), (count, 3)) or not a.flags.c_contiguous
           or not a.flags.aligned for a in (x, f)):
        return None
    array = ct.c_double * (3 * count)
    positions, forces = array.from_buffer_copy(x), array.from_buffer_copy(f)
    vectors = positions, array(), forces
    return vectors, tuple(iter_unpack("=3d", positions)), tuple(iter_unpack("=3d", forces))


@trace.traced("native.confirmation")
def _confirm(session, entry, bulk, arguments, force, x, f, diag, *, basis=None):
    packed = _proposal_vectors(force, x, f) if session.start_policy == "equilibrium" else None
    proposed = EquilibriumBundle(
        packed[1] if packed is not None else _vectors(x),
        ((0.0, 0.0, 0.0),) * force.fast.count,
        packed[2] if packed is not None else _vectors(f),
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
        if packed is None:
            with trace.span("native.confirmation_workspace"):
                trial = ResidentPatch(session.source.workspace, **trial_args)
        else:
            with trace.span("native.confirmation_workspace"):
                trial = ResidentPatch._from_candidate_vectors(session.source.workspace, packed[0], **trial_args)
    finally:
        bulk.records = template
    with trial:
        trial.set_worker_count(session.workers)
        _check_deadline(force.deadline)
        short_metric = None
        if basis in ("cross_condition_inverse", "prefetched_independent_static") and (
                "shortPatchConfirmation" in session.source.identity and entry.steps == 0
                and entry.provenance["ordinal"] >= TESTS_PER_CASE):
            from tyres.tools.tyre_build_short_confirmation import advance
            metric, evidence = advance(trial, session, entry, force, diag, basis)
            if evidence is not None:
                diag["shortGate"] = evidence
            if trial.steps in (20, 40):
                short_metric = metric
        else:
            with trace.span("native.C100"):
                metric = trial.advance(100).completion
        diag["pilotSteps"] += trial.steps
        if (trial.steps != 100 and short_metric is None) or metric is None:
            raise _Rejected("ordinary 100-step native completion metric unavailable")
        diag["nativeResidualN"] = metric.combined_error
        diag["nativeThresholdN"] = metric.threshold
        if (
            not metric.complete
            or not math.isfinite(metric.combined_error)
            or metric.combined_error > metric.threshold
        ):
            raise _Rejected("ordinary 100-step native completion failed")
        # materialize copies the native rotations and constructs their Python
        # objects after a refresh. Also publish valid rotations if a native
        # implementation reports no refresh during its completion block.
        from tyres.tools.tyre_build_patch_terminal import confirmed_progress
        with trace.span("native.materialization"):
            finished = confirmed_progress(trial, short_metric=short_metric)
            if finished is None:
                if not trial.refreshes:
                    ct.memmove(template, trial.view.records, ct.sizeof(template))
                    groups = force.fast._groups(state.bulk_groups, True)
                    trial.state = replace(trial.state, bulk_groups=groups)
                finished = trial.materialize(stopped="converged_block")
        _check_deadline(force.deadline)
        return proposed, finished


@trace.traced("normal.prediction", process_cpu=True)
def _predict_normal_conditions(session, entry, force, graph, factor, positions, diagnostics):
    """Apply one available factor to the other normal equations at this depth."""
    from tyres.tools.tyre_build_patch_normal_parallel import try_predictions
    from tyres.tools.tyre_build_patch_static_pool import NormalPredictionPool, pool_library

    np = force.np
    depth = entry.provenance["ordinal"]
    conditions = session.source.grid.patch_conditions
    point = np.asarray(positions, dtype=np.float64).ravel()
    started = monotonic()
    deadline = min(force.deadline, started + 5.)
    predicted = {}
    pool = getattr(session, "_normal_prediction_pool", None)
    if pool is None and getattr(session.source, "preparation", None) is not None:
        library = pool_library(session.source.workspace)
        if library is not None:
            pool = session._normal_prediction_pool = NormalPredictionPool(library)
    def target_at(ordinal):
        prepared, settings, sweep = session._test_inputs(ordinal, session.source.base)
        if settings["target_x"] or settings["target_z"]:
            return None
        return replace(entry, prepared=prepared, settings=settings, sweep=sweep,
                       state=prepared.state, contact=prepared.plane_magnitudes, history=session.source.history)

    ordinals = tuple(case * TESTS_PER_CASE + depth for case, condition in enumerate(conditions[1:], 1)
                     if condition != conditions[0])
    numerical_errors = (_Rejected, ArithmeticError, ValueError, MemoryError)
    concurrent = try_predictions(session, pool, ordinals, target_at, point, force, graph, factor, deadline,
                                 diagnostics, broyden=_broyden, coefficient_digest=_coefficient_digest,
                                 numerical_errors=numerical_errors)
    if concurrent is not None:
        diagnostics.update(predictedTests=len(concurrent), predictionSeconds=monotonic() - started)
        return concurrent
    for ordinal in ordinals:
        if monotonic() >= deadline:
            continue
        try:
            target = target_at(ordinal)
            if target is None:
                continue
            with ExitStack() as lifetime:
                stats = dict(forceCalls=0, factorizations=0)
                residual = pool.bind(session, target, np, stats, deadline, type(force)) if pool is not None else None
                if residual is None:
                    _, _, residual = _bind_static(session, target, np, stats, deadline, lifetime)
                residual.start = point
                x, _, _ = _broyden(residual, graph, factor,
                                    deadline=min(deadline, monotonic() + .6), updates=24)
                x.flags.writeable = False
                predicted[ordinal] = (_coefficient_digest(residual), x)
        except numerical_errors:
            continue
    if pool is not None:
        pool.park()
    diagnostics.update(predictedTests=len(predicted), predictionSeconds=monotonic() - started)
    return predicted


class PatchEquilibriumSolver:
    """Single-session candidate; at most one authenticated ancestor LU is retained."""

    def __init__(self, *, include_tangential=False):
        self._graph_key = None
        self._graph = None
        self._accepted = None
        self._published = PublishedEquilibria()
        self._predictions = {}
        self._pending_predictions = None
        if type(include_tangential) is not bool:
            raise ValueError("include_tangential must be true or false")
        self._include_tangential = include_tangential

    def remember_terminal(self, session, path, report, report_sha):
        """Track an uninterrupted chain of terminals admitted after publication."""
        self._check_prediction_chain(session, report["provenance"])
        self._published.remember(session, path, report, report_sha)
        pending, self._pending_predictions = self._pending_predictions, None
        if pending is None:
            return
        source_ordinal, source_positions, candidates = pending
        if (source_ordinal != report["ordinal"] or not report["complete"]
                or report["provenance"]["positionBranch"] != "certified_patch_equilibrium"
                or report["provenance"]["selectedPositionsSha256"] != source_positions):
            return
        retained = sum(candidate[1].nbytes for candidate in self._predictions.values())
        for ordinal, (coefficients, positions) in candidates.items():
            if retained + positions.nbytes > 48 * 1024**2:
                break
            self._predictions[ordinal] = (coefficients, positions, source_ordinal, path, report_sha)
            retained += positions.nbytes

    def _check_prediction_chain(self, session, provenance):
        if (self._published.owner is None or self._published.owner() is not session
                or self._published.tip != (provenance["ordinal"] - 1, provenance["previous"])):
            self._predictions.clear()

    def _unloaded_positions(self, session, entry, force, diagnostics):
        if not any(force.config.loads[2:4]) or entry.position_proof.get("cache_used"):
            return None
        found = self._published.find(session, entry,
            _coefficient_digest(force, strip_tangential_load=True), unloaded=True)
        if found is None:
            return None
        source, positions = found
        diagnostics["loadContinuation"] = dict(
            sourceReportSha256=source.link["reportSha256"],
            sourceManifestSha256=source.link["manifestSha256"],
            sourceOrdinal=source.ordinal,
        )
        return positions

    def try_candidate(self, session, entry, *, max_seconds, max_steps):
        """Try to certify a complete fresh patch test, leaving entry unchanged.

        max_steps is the remaining ordinary integration budget. At least 100
        steps are required. The wall budget covers binding, solving and the
        independent C check. A running native/SciPy call is checked on return.
        Diagnostic times use seconds and include unsuccessful candidate work.
        """
        self._pending_predictions = None
        self._check_prediction_chain(session, entry.provenance)
        with ExitStack() as resources:
            return self._try_candidate(session, entry, max_seconds, max_steps, resources)

    def _try_candidate(self, session, entry, max_seconds, max_steps, resources):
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
            if type(max_steps) is not int or max_steps < 100:
                raise _Rejected("fewer than 100 native steps available")
            inputs = entry.prepared.assembly_inputs
            _MeshGraph.check_capacity(inputs["sections"], inputs["layers"], len(inputs["inner_geometry"]))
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
            prediction = self._predictions.pop(ordinal, None)
            continuation_attempted = False
            same_attempted = False
            # Rebind independent storage after a failed reused solve or pilot.
            # No counter, force, rotation or secant from a failed trial survives.
            while True:
                _check_deadline(deadline)
                if max_steps - diag["pilotSteps"] < 100:
                    raise _Rejected(
                        "remaining budget cannot confirm another native trial"
                    )
                resources.close()
                bulk, arguments, force = _bind_static(session, entry, np, diag, deadline, resources)
                if any(force.config.loads[2:4]) and not self._include_tangential:
                    raise _Rejected("tangential load cases use the reference start")
                digest = _coefficient_digest(force)
                if prediction is not None and prediction[0] != digest:
                    prediction = None
                diag["staticCoefficientsSha256"] = digest
                if not any(force.config.loads[2:4]):
                    diag["unloadedEquationSha256"] = _coefficient_digest(
                        force, strip_tangential_load=True)
                c = force.config
                incidence = np.ctypeslib.as_array(c.indices, shape=(8*c.cell_count,))
                key = (c.S, c.L, c.N, force.radius, hashlib.sha256(incidence).digest())
                if self._graph_key != key:
                    _MeshGraph.verify_topology(np, c, incidence)
                    self._graph = _MeshGraph(np, *key[:4], deadline)
                    self._graph_key = key
                same = (None if same_attempted or prediction is not None
                        else self._published.find(session, entry, digest))
                reused = (prediction is None and same is None and prior is not None
                          and prior.allows(session, entry, digest))
                unloaded = (
                    None
                    if continuation_attempted or reused or same is not None or prediction is not None
                    else self._unloaded_positions(session, entry, force, diag)
                )
                try:
                    started = monotonic()
                    try:
                        if prediction is not None:
                            _, x, source_ordinal, source_path, source_sha = prediction
                            try:
                                source_matches = sha(source_path) == source_sha
                            except OSError:
                                source_matches = False
                            if not source_matches:
                                raise _Rejected("normal predictor source report changed")
                            f = force(x)
                            diag["staticResidualN"] = _merit(np, f)
                            if diag["staticResidualN"] > c.threshold:
                                raise _Rejected("normal predictor fails the current static residual")
                            diag["predictionAnchorOrdinal"] = source_ordinal
                            diag["predictionAnchorReportSha256"] = source_sha
                            basis, factor, anchor = "cross_condition_inverse", None, ordinal
                        elif same is not None:
                            basis = "identical_equation"
                            same_attempted = True
                            source, positions = same
                            diag["identicalEquationOrdinal"] = source.ordinal
                            x = np.ascontiguousarray(positions, dtype=np.float64).ravel()
                            f = force(x)
                            diag["staticResidualN"] = _merit(np, f)
                            if diag["staticResidualN"] > c.threshold:
                                raise _Rejected("published equilibrium fails current static residual")
                            factor, anchor = None, ordinal
                        elif reused:
                            basis = "previous"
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
                            if unloaded is not None:
                                basis = "prescribed_load_continuation"
                                continuation_attempted = True
                                x, f, factor = _continue_tangential_load(
                                    force, self._graph, coo_matrix, splu, unloaded, diag
                                )
                            else:
                                basis = "fresh"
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
                            session, entry, bulk, arguments, force, x, f, diag, basis=basis
                        )
                    finally:
                        diag["nativeGateSeconds"] += monotonic() - started
                except _Rejected as err:
                    if prediction is not None:
                        diag["normalPredictionRejected"] = str(err)
                        prediction = None
                        continue
                    if same is not None:
                        diag["identicalEquationRejected"] = str(err)
                        continue
                    if unloaded is not None:
                        diag["loadContinuation"]["rejected"] = str(err)
                        continue
                    if not reused:
                        raise
                    diag["reuseRejected"] = str(err)
                    prior = factor = None
                    continue
                if factor is not None:
                    self._accepted = _AcceptedFactor(
                        weakref.ref(session),
                        digest,
                        ordinal,
                        anchor,
                        positions_sha256(finished.state.positions),
                        factor,
                    )
                    if (ordinal < TESTS_PER_CASE and hasattr(session, "_test_inputs")
                            and not any(force.config.loads[2:4])):
                        candidates = _predict_normal_conditions(
                            session, entry, force, self._graph, factor, finished.state.positions, diag)
                        self._pending_predictions = ordinal, positions_sha256(proposal.positions), candidates
                bundle, progress = proposal, finished
                diag.update(
                    selected="equilibrium",
                    reason="native C trial converged",
                    candidateBasis=basis,
                )
                break
        except (_Rejected, ValueError, ArithmeticError, MemoryError) as err:
            diag["reason"] = str(err) or type(err).__name__
        diag["elapsedSeconds"] = monotonic() - start
        return EquilibriumAttempt(bundle, progress, diag)
