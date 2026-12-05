"""Resume a hash-validated Batch Patch state with the separate fast backend.

Every fast checkpoint binds to its original Batch parent. Migration is explicit;
later fast resumes require the same parent and full new provenance.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_contact_solver import advance_patch_contact
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.patch_contact_checkpoint import load, save
from tyres.tools.solve_patch_contact_bounded import _provenance, _records, sha


def _raw_inputs(controls: Path, history_file: Path):
    base = json.loads(controls.read_text())
    if "controls" in base:
        base = base["controls"]
    raw = json.loads(history_file.read_text())
    if "adaptive_history" in raw:
        raw = raw["adaptive_history"]
    if set(raw) != set(AdaptiveHistory.__dataclass_fields__):
        raise ValueError("Explicit adaptive-history fields required")
    return base, AdaptiveHistory(**raw)


def _fast_provenance(batch: dict, parent: Path) -> dict:
    parent_manifest = parent / "manifest.json"
    if parent_manifest.stat().st_size > 65536:
        raise ValueError("Batch parent manifest too large")
    manifest = json.loads(parent_manifest.read_text())
    if manifest.get("schema") != 1 or manifest.get("provenance") != batch:
        raise ValueError("Batch parent provenance mismatch")
    native_dir = ROOT / "tyres/output/reconstruction/native"
    source_paths = (
        "tyres/reconstruction/qsa_fast_backend.py",
        "tyres/tools/solve_patch_contact_fast_bounded.py",
        "tyres/tools/native/rf2_qsa_fast.c",
        "tyres/tools/native/rf2_bulk_batch.c",
        "tyres/tools/native/rf2_bulk.c",
        "tyres/tools/native/rf2_qsa_stages.c",
    )
    return {**batch,
            "backend": "fast",
            "binary_sha256": {**batch["binary_sha256"],
                              "rf2_qsa_fast.dll": sha(native_dir / "rf2_qsa_fast.dll")},
            "source_files": {**batch["source_files"],
                             **{name: sha(ROOT / name) for name in source_paths}},
            "fast_build_sha256": sha(native_dir / "rf2_qsa_fast.build.json"),
            "batch_parent": {
                "manifest_sha256": sha(parent_manifest),
                "state_sha256": manifest["state_sha256"],
                "control_sha256": manifest["control_sha256"],
            }}


def solve(*, tgm: Path, grid: Path, controls: Path, history_file: Path,
          grid_origin: str, controls_origin: str, history_origin: str,
          case: int, test: int, parent_batch_checkpoint: Path,
          resume_fast: Path | None, step_limit: int, deadline_seconds: float,
          checkpoint: Path | None, getters_per_block: int = 2) -> dict:
    origins = (grid_origin, controls_origin, history_origin)
    if any(value not in ("source", "native", "source_native_seeded")
           for value in origins) or getters_per_block not in (0, 2):
        raise ValueError("Explicit valid input origins and getter policy required")
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ("GaugePressure", "CarcassTemperature", "RotationSquared"))
    records, grid_kind = _records(
        grid, counts=tuple(map(len, axes)), nodes=len(geometry_from_tgm(model)))
    base, initial_history = _raw_inputs(controls, history_file)
    prepared, settings, sweep = prepare_patch_source_test(
        model, base, structural_records=records, case=case, test=test,
        normal=(0.0, 1.0, 0.0))
    batch = _provenance(
        tgm, grid, controls, history_file, grid_origin=grid_origin,
        controls_origin=controls_origin, history_origin=history_origin,
        case=case, test=test, plane_offset_m=settings["plane_offset"],
        backend="batch", getters_per_block=getters_per_block)
    parent_batch_checkpoint = Path(parent_batch_checkpoint)
    parent_state, parent_contact, parent_history, parent_steps = load(
        parent_batch_checkpoint, prepared.state, expected_provenance=batch)
    fast_provenance = _fast_provenance(batch, parent_batch_checkpoint)
    if resume_fast is None:
        state, contact, history, steps = (
            parent_state, parent_contact, parent_history, parent_steps)
    else:
        state, contact, history, steps = load(
            resume_fast, prepared.state, expected_provenance=fast_provenance)
        if steps < parent_steps:
            raise ValueError("Fast checkpoint predates its Batch parent")
    if parent_steps < 1 or step_limit <= steps or step_limit > 30000:
        raise ValueError("Step limit must advance a positive parent state within 30000")
    folder = ROOT / "tyres/output/reconstruction/native"
    inputs = {**prepared.assembly_inputs,
              "stage_kernel": NativeQsaStages(folder / "rf2_qsa_stages.dll"),
              "bulk_batch_kernel": NativeBulkBatch(folder / "rf2_bulk_batch.dll")}
    fast = FastQsaBackend(folder / "rf2_qsa_fast.dll",
                          state=state, assembly_inputs=inputs)
    progress = advance_patch_contact(
        state, contact, history, assembly_inputs=inputs,
        gas=prepared.gas, step_factor=settings["step_factor"],
        time_scale_s=settings["time_scale_s"],
        goal_load_n=settings["goal_load_n"], steps_done=steps,
        step_limit=step_limit, deadline_seconds=deadline_seconds,
        step_function=fast.step, force_getter=fast.observe,
        getters_per_block=getters_per_block)
    if checkpoint is not None:
        save(checkpoint, progress, provenance=fast_provenance)
    metric = progress.completion
    return {"case": case, "test": test, "steps": progress.steps,
            "grid_kind": grid_kind, "backend": "fast",
            "getters_per_block": getters_per_block,
            "getter_calls_this_segment": progress.getter_calls,
            "stopped": progress.stopped,
            "completion_checked": metric is not None,
            "complete": metric.complete if metric is not None else False,
            "combined_error_n": metric.combined_error if metric is not None else None,
            "threshold_n": metric.threshold if metric is not None else None,
            "plane_offset_m": settings["plane_offset"],
            "nominal_deflection_step_m": sweep["nominal_deflection_step_m"],
            "provenance": fast_provenance,
            "batch_parent_steps": parent_steps,
            "source_only": all(origin == "source" for origin in origins)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tgm", "grid", "controls", "history"):
        parser.add_argument("--" + name, type=Path, required=True)
    origins = ("source", "native", "source_native_seeded")
    for name in ("grid", "controls", "history"):
        parser.add_argument("--" + name + "-origin", choices=origins, required=True)
    parser.add_argument("--case", type=int, required=True)
    parser.add_argument("--test", type=int, required=True)
    parser.add_argument("--parent-batch-checkpoint", type=Path, required=True)
    parser.add_argument("--resume-fast", type=Path)
    parser.add_argument("--step-limit", type=int, required=True)
    parser.add_argument("--deadline-seconds", type=float, default=120.0)
    parser.add_argument("--getters-per-block", type=int, choices=(0, 2), default=2)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists() or (args.checkpoint is not None and args.checkpoint.exists()):
        parser.error("Fresh output and checkpoint paths required")
    result = solve(tgm=args.tgm, grid=args.grid, controls=args.controls,
                   history_file=args.history, grid_origin=args.grid_origin,
                   controls_origin=args.controls_origin, history_origin=args.history_origin,
                   case=args.case, test=args.test,
                   parent_batch_checkpoint=args.parent_batch_checkpoint,
                   resume_fast=args.resume_fast, step_limit=args.step_limit,
                   deadline_seconds=args.deadline_seconds, checkpoint=args.checkpoint,
                   getters_per_block=args.getters_per_block)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: result[key] for key in
                      ("case", "test", "steps", "stopped", "complete", "source_only")},
                     indent=2))


if __name__ == "__main__":
    main()
