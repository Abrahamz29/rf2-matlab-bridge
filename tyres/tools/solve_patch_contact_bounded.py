"""Run one bounded PatchV1 contact test from TGM and a solved grid payload.

Grid and inherited-controller provenance are mandatory and recorded. A native
grid is allowed for isolated solver validation but never labelled source-only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_automated import AdaptiveHistory  # noqa: E402
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test  # noqa: E402
from tyres.reconstruction.qsa_patch_contact_solver import advance_patch_contact  # noqa: E402
from tyres.reconstruction.qsa_patch_batch_backend import refresh_observation_batched  # noqa: E402
from tyres.reconstruction.qsa_relaxation_driver import refresh_observation  # noqa: E402
from tyres.reconstruction.qsa_step_batched import nonaxisymmetric_step as batch_step  # noqa: E402
from tyres.reconstruction.native_bulk import NativeHexForce  # noqa: E402
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch  # noqa: E402
from tyres.reconstruction.native_qsa_stages import NativeQsaStages  # noqa: E402
from tyres.reconstruction.native_sse import load_rsqrtss  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402
from tyres.tools.patch_contact_checkpoint import load, save  # noqa: E402
from tyres.tools.qsa_replay_checkpoint import active_source_paths, runtime_identity  # noqa: E402


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _records(path: Path, *, counts: tuple[int, int, int], nodes: int):
    raw = path.read_bytes()
    points = counts[0] * counts[1] * counts[2]
    full_words, profile_words = 24 + 4 * nodes, 4 * nodes
    if len(raw) == 8 * full_words * points:
        words, kind = full_words, "full_lookup_records"
    elif len(raw) == 8 * profile_words * points:
        words, kind = profile_words, "outer_profiles_only"
    else:
        raise ValueError("Structural grid byte count differs from TGM axes/nodes")
    return tuple(tuple(values) for values in struct.iter_unpack(f"<{words}d", raw)), kind


def _provenance(tgm: Path, grid: Path, controls: Path, history: Path,
                *, grid_origin: str, controls_origin: str,
                history_origin: str, case: int, test: int,
                plane_offset_m: float, backend: str,
                getters_per_block: int) -> dict:
    own = [ROOT / path for path in (
        "tyres/reconstruction/qsa_patch_plane_prepare.py",
        "tyres/reconstruction/qsa_patch_structural_grid.py",
        "tyres/reconstruction/qsa_patch_source_setup.py",
        "tyres/reconstruction/qsa_patch_contact_solver.py",
        "tyres/reconstruction/qsa_patch_batch_backend.py",
        "tyres/reconstruction/qsa_force_assembly_batched.py",
        "tyres/reconstruction/qsa_step_batched.py",
        "tyres/reconstruction/native_bulk_batch.py",
        "tyres/tools/patch_contact_checkpoint.py",
        "tyres/tools/solve_patch_contact_bounded.py")]
    paths = sorted(set((*active_source_paths(ROOT), *own)),
                   key=lambda p: p.relative_to(ROOT).as_posix())
    native_dir = ROOT / 'tyres/output/reconstruction/native'
    binaries = () if backend == 'python' else (
        'rf2_bulk.dll', 'rf2_qsa_stages.dll', 'rf2_sse.dll')
    if backend == 'batch':
        binaries += ('rf2_bulk_batch.dll',)
    return {"tgm_sha256": sha(tgm), "grid_sha256": sha(grid),
            "controls_sha256": sha(controls), "history_sha256": sha(history),
            "case": case, "test": test, "plane_offset_m": plane_offset_m,
            "backend": backend, "getters_per_block": getters_per_block,
            "binary_sha256": {name: sha(native_dir / name) for name in binaries},
            "grid_origin": grid_origin, "controls_origin": controls_origin,
            "history_origin": history_origin,
            "runtime": runtime_identity(),
            "source_files": {path.relative_to(ROOT).as_posix(): sha(path)
                             for path in paths}}


def solve(*, tgm: Path, grid: Path, controls: Path, history_file: Path,
          grid_origin: str, controls_origin: str, history_origin: str,
          case: int, test: int,
          step_limit: int, deadline_seconds: float, resume: Path | None,
          checkpoint: Path | None, backend: str = 'python',
          getters_per_block: int = 0) -> dict:
    if any(origin not in ("source", "native", "source_native_seeded") for origin in
           (grid_origin, controls_origin, history_origin)):
        raise ValueError("Grid, controller and history origin must be declared")
    if backend not in ('python', 'compiled', 'batch'):
        raise ValueError('Explicit Python, compiled or batch backend required')
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ("GaugePressure", "CarcassTemperature", "RotationSquared"))
    from tyres.reconstruction.qsa_geometry import geometry_from_tgm
    nodes = len(geometry_from_tgm(model))
    records, grid_kind = _records(grid, counts=tuple(len(axis) for axis in axes), nodes=nodes)
    base = json.loads(controls.read_text())
    if "controls" in base:
        base = base["controls"]
    raw_history = json.loads(history_file.read_text())
    if "adaptive_history" in raw_history:
        raw_history = raw_history["adaptive_history"]
    if set(raw_history) != set(AdaptiveHistory.__dataclass_fields__):
        raise ValueError("Explicit adaptive-history fields required")
    history = AdaptiveHistory(**raw_history)
    prepared, settings, sweep = prepare_patch_source_test(
        model, base, structural_records=records, case=case, test=test,
        normal=(0.0, 1.0, 0.0))
    provenance = _provenance(
        tgm, grid, controls, history_file, grid_origin=grid_origin,
        controls_origin=controls_origin, history_origin=history_origin,
        case=case, test=test, plane_offset_m=settings["plane_offset"],
        backend=backend, getters_per_block=getters_per_block)
    inputs = dict(prepared.assembly_inputs)
    step_function = None
    getter = refresh_observation if getters_per_block else None
    if backend in ('compiled', 'batch'):
        native_dir = ROOT / 'tyres/output/reconstruction/native'
        inputs.update(bulk_force_kernel=NativeHexForce(native_dir / 'rf2_bulk.dll'),
                      stage_kernel=NativeQsaStages(native_dir / 'rf2_qsa_stages.dll'),
                      rsqrtss=load_rsqrtss(native_dir / 'rf2_sse.dll'))
    if backend == 'batch':
        inputs['bulk_batch_kernel'] = NativeBulkBatch(
            ROOT / 'tyres/output/reconstruction/native/rf2_bulk_batch.dll')
        step_function = batch_step
        getter = refresh_observation_batched if getters_per_block else None
    state, contact, steps = prepared.state, prepared.plane_magnitudes, 0
    if resume is not None:
        state, contact, history, steps = load(
            resume, prepared.state, expected_provenance=provenance)
    progress = advance_patch_contact(
        state, contact, history, assembly_inputs=inputs,
        gas=prepared.gas, step_factor=settings["step_factor"],
        time_scale_s=settings["time_scale_s"],
        goal_load_n=settings["goal_load_n"], steps_done=steps,
        step_limit=step_limit, deadline_seconds=deadline_seconds,
        **({} if step_function is None else {'step_function': step_function}),
        force_getter=getter, getters_per_block=getters_per_block)
    if checkpoint is not None:
        save(checkpoint, progress, provenance=provenance)
    metric = progress.completion
    return {"case": case, "test": test, "steps": progress.steps,
            "grid_kind": grid_kind,
            "backend": backend, "getters_per_block": getters_per_block,
            "getter_calls_this_segment": progress.getter_calls,
            "stopped": progress.stopped,
            "completion_checked": metric is not None,
            "complete": metric.complete if metric is not None else False,
            "combined_error_n": metric.combined_error if metric is not None else None,
            "threshold_n": metric.threshold if metric is not None else None,
            "plane_offset_m": settings["plane_offset"],
            "nominal_deflection_step_m": sweep["nominal_deflection_step_m"],
            "provenance": provenance,
            "source_only": all(origin == "source" for origin in
                               (grid_origin, controls_origin, history_origin))}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tgm", type=Path, required=True)
    parser.add_argument("--grid", type=Path, required=True,
                        help="Raw little-endian LookupV2 records or 4*N outer profiles")
    parser.add_argument("--controls", type=Path, required=True)
    parser.add_argument("--history", type=Path, required=True)
    origins = ("source", "native", "source_native_seeded")
    parser.add_argument("--grid-origin", choices=origins, required=True)
    parser.add_argument("--controls-origin", choices=origins, required=True)
    parser.add_argument("--history-origin", choices=origins, required=True)
    parser.add_argument("--case", type=int, required=True)
    parser.add_argument("--test", type=int, required=True)
    parser.add_argument("--step-limit", type=int, required=True)
    parser.add_argument("--backend", choices=('python', 'compiled', 'batch'),
                        default='python')
    parser.add_argument("--getters-per-block", type=int, choices=(0, 2),
                        default=0)
    parser.add_argument("--deadline-seconds", type=float, default=120.0)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or (args.checkpoint is not None and args.checkpoint.exists()):
        parser.error("Fresh output and checkpoint paths required")
    report = solve(tgm=args.tgm, grid=args.grid, controls=args.controls,
                   history_file=args.history, grid_origin=args.grid_origin,
                   controls_origin=args.controls_origin,
                   history_origin=args.history_origin, case=args.case,
                   test=args.test, step_limit=args.step_limit,
                   deadline_seconds=args.deadline_seconds, resume=args.resume,
                   checkpoint=args.checkpoint, backend=args.backend,
                   getters_per_block=args.getters_per_block)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: report[key] for key in
                      ("case", "test", "steps", "stopped", "complete",
                       "source_only")}, indent=2))


if __name__ == "__main__":
    main()
