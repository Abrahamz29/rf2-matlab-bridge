"""Run an isolated Patch continuation from an undeformed TGM cross-section."""

import argparse
import ctypes
import hashlib
import json
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

from native_case import NativeCase, np
from continuation import ContactRing, solve, merit
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_initialization import build_mesh
from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary, ResidentPatch
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.tyre_build_patch_equilibrium import _MeshGraph, _Rejected, _broyden


def snapshot(core, arguments, prepared):
    with ResidentPatch(core, **arguments) as workspace:
        c = workspace.config
        n, cells = workspace.view.count, c.cell_count
        sizes = dict(
            m=n,
            g=c.N,
            indices=8 * cells,
            reference=24 * cells,
            scales=cells,
            maps=120 * cells,
            ends=8,
            links=32 * c.N,
            anchor_targets=3 * n,
            anchor_k=c.N,
            plane_k=c.N,
        )
        result = {}
        for field, _ in c._fields_:
            item = getattr(c, field)
            result[field] = (
                np.ctypeslib.as_array(item, shape=(sizes[field],)).copy()
                if field in sizes
                else np.asarray(item).copy()
            )
        result["records"] = np.ctypeslib.as_array(
            workspace.view.records, shape=(230 * cells,)
        ).copy()
        state, history = arguments["state"], arguments["history"]
        if np.any(np.asarray(state.velocities) != 0.0):
            raise ValueError("This fresh-Patch study requires zero initial velocity")
        result.update(
            x0=np.asarray(state.positions).ravel(),
            f0=np.asarray(state.forces).ravel(),
            contact0=np.asarray(arguments["contact"]),
            rim_volume=prepared.gas.rim_volume,
            inner_profile=np.array(prepared.assembly_inputs["inner_geometry"])[:, 0],
            initial=np.array(
                [
                    arguments["steps"],
                    state.step_counter,
                    history.counter,
                    history.stagnant_samples,
                    history.previous_mean,
                    history.previous_previous_mean,
                    history.reference_mean,
                    state.ramp,
                    state.damping,
                ]
            ),
        )
    return result


def export(o):
    """Export either source-TGM settings, or an authenticated ordinary grid with its true controller."""
    core = PatchWorkspaceLibrary(o.dll)
    if o.run:
        import gzip
        from tyres.tools.tyre_build_grid_patch_resident import ResidentGridPatch
        from tyres.tools.tyre_build_grid_patch import TESTS_PER_CASE

        with ResidentGridPatch(o.run / "structure.json", o.dll) as session:
            ordinal = o.case * TESTS_PER_CASE + o.test
            previous = (
                o.run / f"patch/segment-{ordinal - 1:04}/result.json"
                if ordinal
                else None
            )
            data = session.prepare(previous_report=previous)
            bulk, arguments = session.native_arguments(data)
            fixed = snapshot(core, arguments, data.prepared)
            fixed["tgm_sha256"] = session.source.grid.model.sha256
            # References have a separate file and the solver opens them only after a gate.
            terminal = session.terminal(
                o.run / f"patch/segment-{ordinal:04}/result.json"
            )
            folder = terminal.row[2]
            with gzip.open(folder / "state.json.gz", "rt") as source:
                positions = np.array(json.load(source)["positions"])
            np.savez(
                o.out / f"verify-{o.key}.npz",
                xref=positions,
                contactref=terminal.row[3]["contact"],
                reference_steps=terminal.row[1]["patchSteps"],
            )
    else:
        from tyres.tools.verify_qsa_patch_static import source_case_arguments

        model, prepared, settings, bulk, arguments = source_case_arguments(
            o.tgm, o.case, o.test
        )
        fixed = snapshot(core, arguments, prepared)
        fixed["tgm_sha256"] = model.sha256
    np.savez(o.out / f"start-{o.key}.npz", **fixed)


class TargetResidual:
    def __init__(self, model, positions):
        self.model, self.np, self.config, self.start = model, np, model.c, positions
        grid = positions.reshape(model.S, model.L, model.N, 3)
        self.mesh_spacing = float(
            min(
                np.median(np.linalg.norm(np.diff(grid, axis=2), axis=-1)),
                np.median(np.linalg.norm(np.roll(grid, 1, axis=0) - grid, axis=-1)),
            )
        )
        self.difference_step = (
            2 * np.sqrt(np.finfo(float).eps) * np.max(np.abs(positions))
        )

    def __call__(self, positions):
        return self.model.force(positions)


class AnchorInverse:
    def __init__(self, model, positions):
        start = perf_counter()
        self.graph = _MeshGraph(
            np, model.S, model.L, model.N, model.radius, start + 15.0
        )
        after_graph = perf_counter()
        residual = TargetResidual(model, positions)
        matrix = self.graph.tangent(
            residual, positions, residual(positions), coo_matrix
        )
        after_fd = perf_counter()
        direction = np.random.default_rng(42).standard_normal(len(positions))
        direction /= np.max(np.abs(direction))
        h = residual.difference_step
        exact = (
            residual(positions + h * direction) - residual(positions - h * direction)
        ) / (2 * h)
        err = float(np.linalg.norm(matrix @ direction - exact) / np.linalg.norm(exact))
        if not np.isfinite(err) or err >= 1.0e-4:
            raise ValueError("anchor tangent directional check failed")
        start_lu = perf_counter()
        p = self.graph.permutation
        self.lu = splu(
            matrix[p, :][:, p].tocsc(),
            permc_spec="NATURAL",
            diag_pivot_thresh=0.0,
            options={"SymmetricMode": True},
        )
        self.metrics = dict(
            graphSeconds=after_graph - start,
            fdSeconds=after_fd - after_graph,
            factorSeconds=perf_counter() - start_lu,
            directionalRelativeError=err,
            sparseNonzeros=matrix.nnz,
            factorNonzeros=self.lu.nnz,
        )

    def precondition(self, model, positions):
        permutation = self.graph.permutation

        def apply(rhs):
            result = np.empty_like(rhs)
            result[permutation] = self.lu.solve(rhs[permutation])
            return result

        return apply, 0


def options(iterations, linear, limit, seconds, rtol):
    return SimpleNamespace(
        iterations=iterations, linear=linear, limit=limit, seconds=seconds, rtol=rtol
    )


def read_case(o, key, geom, model_sha):
    with np.load(o.inputs / f"start-{key}.npz", allow_pickle=False) as data:
        fixed = dict(data)
    if "tgm_sha256" in fixed and str(fixed["tgm_sha256"]) != model_sha:
        raise ValueError("export belongs to another source TGM")
    source_profile = np.array([v.inner[0] for v in geom])
    if not np.array_equal(source_profile, fixed["inner_profile"]):
        raise ValueError("source geometry differs")
    case = NativeCase(dict(fixed, dll_path=str(o.dll.resolve())), workers=o.workers)
    _MeshGraph.verify_topology(np, case.c, case.a["indices"])
    return case


def confirm(o, key, m, x, row):
    residual = merit(m.force(x))
    if not np.isfinite(residual) or residual > m.c.threshold:
        raise ValueError("target static residual rejected")
    row["staticResidualN"] = residual
    xx, cc, gate = m.regular(100, 30, candidate=x)
    row["gate"] = gate
    if not gate["converged"] or gate["steps"] != 100:
        raise ValueError("ordinary C trial rejected")
    row["observations"] = m.observed(xx, cc)
    prior = o.inputs / f"verify-{key}.npz"
    if prior.is_file():
        with np.load(prior, allow_pickle=False) as oracle:
            row["regularSteps"] = int(oracle["reference_steps"])
            row["comparison"] = m.compare(
                xx, cc, oracle["xref"].ravel(), oracle["contactref"].ravel()
            )
    return xx


def main(o):
    model = load_tgm(o.tgm).require_valid()
    geom = geometry_from_tgm(model)
    base = read_case(o, o.base, geom, model.sha256)
    result = dict(
        sourceTgmSha256=model.sha256,
        coreSha256=base.core.binary_sha256,
        staticSha256=base.st.binary_sha256,
        anchorKey=o.base,
        cases=[],
    )
    try:
        # The anchor does not read the stored dynamic start coordinates or any earlier Patch endpoint.
        x = np.array(
            [
                n.position
                for n in build_mesh(
                    [n.inner for n in geom],
                    [n.outer for n in geom],
                    section_count=base.S,
                    layer_count=base.L,
                )
            ]
        ).ravel()
        t = perf_counter()
        ring = ContactRing(base, x)
        anchor = dict(
            fourierSeconds=perf_counter() - t,
            fourierForceCalls=ring.free_calls,
            fourierStoredBytes=ring.stored_bytes,
        )
        t = perf_counter()
        x, _, trace = solve(base, x, ring, options(32, 48, 0.004, 40, 0.05))
        anchor.update(
            solveSeconds=perf_counter() - t,
            trace=trace,
            forceCallsBeforeConfirmation=base.calls,
        )
        x = confirm(o, o.base, base, x, anchor)
        result["anchor"] = anchor
        if not o.targets:
            return result
        calls = base.calls
        shared = AnchorInverse(base, x)
        shared.metrics["forceCalls"] = base.calls - calls
        result["sharedInverse"] = shared.metrics
        for key in o.targets:
            current = read_case(o, key, geom, model.sha256)
            try:
                if (base.S, base.L, base.N) != (
                    current.S,
                    current.L,
                    current.N,
                ) or not np.array_equal(base.a["indices"], current.a["indices"]):
                    raise ValueError("incompatible periodic mesh")
                force = TargetResidual(current, x.copy())
                t = perf_counter()
                row = dict(key=key)
                try:
                    target, _, iterations = _broyden(
                        force, shared.graph, shared.lu, deadline=t + 6.0, updates=64
                    )
                    row["inverseSecantIterations"] = iterations
                except _Rejected as error:
                    row["secantRejection"] = str(error)
                    target, _, row["krylovTrace"] = solve(
                        current, x.copy(), shared, options(12, 20, 0.003, 12, 0.1)
                    )
                row.update(
                    solveSeconds=perf_counter() - t,
                    forceCallsBeforeConfirmation=current.calls,
                )
                confirm(o, key, current, target, row)
                result["cases"].append(row)
            finally:
                current.close()
        return result
    finally:
        base.close()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    pack = commands.add_parser("export")
    source = pack.add_mutually_exclusive_group(required=True)
    source.add_argument("--run", type=Path)
    source.add_argument("--tgm", type=Path)
    pack.add_argument("--dll", type=Path, required=True)
    pack.add_argument("--out", type=Path, required=True)
    pack.add_argument("--case", type=int, required=True)
    pack.add_argument("--test", type=int, required=True)
    pack.add_argument("--key", required=True)
    experiment = commands.add_parser("run")
    for option in ("tgm", "inputs", "out", "dll"):
        experiment.add_argument("--" + option, type=Path, required=True)
    experiment.add_argument("--base", required=True)
    experiment.add_argument("--targets", nargs="*", default=[])
    experiment.add_argument("--workers", type=int, default=6)
    args = cli.parse_args()
    if args.command == "export":
        args.out.mkdir(exist_ok=True, parents=True)
        export(args)
    else:
        output = main(args)
        args.out.write_text(
            json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8"
        )
