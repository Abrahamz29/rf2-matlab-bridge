"""Capture bounded, phase-labelled source Case-1 states for native comparison.

``exit`` is immediately after axisymmetric_step. ``scheduled_model`` is after
the modeled completion metric and adaptive update, before the next integration.
The source does not model a possible native UI-getter force rewrite between
those phases; that difference must be measured, not silently fitted away.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from solve_sport_case1_bounded import _source_start, COUNT, ACTIVE, SECTIONS
from pilot_sport_case1_from_case0 import _recompute
from tyres.tools.run_qsa_relaxation import read_checkpoint, write_checkpoint
from tyres.reconstruction.qsa_automated import adaptive_update
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_convergence import completion_metric

POINTS = (1, 2, 8, 100)
FIELDS = ("forces", "velocities", "positions")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def vector_bytes(rows: tuple[tuple[float, ...], ...], width: int) -> bytes:
    if any(len(row) != width for row in rows):
        raise ValueError("Vector width mismatch")
    return b"".join(struct.pack("<" + "d" * width, *row) for row in rows)


def _snapshot(out: Path, phase: str, step: int, state, contact, previous,
              history, metric, source: dict, prepared) -> dict:
    stem = f"step{step:03d}-{phase}"
    state_path = out / f"{stem}.state.json.gz"
    contact_path = out / f"{stem}.contact.f64le"
    previous_path = out / f"{stem}.active-previous-force.f64le"
    source_digest = digest(json.dumps(source, sort_keys=True, separators=(",", ":"),
                                      allow_nan=False).encode())
    write_checkpoint(state_path, state, iteration=step,
                     source_sha256=source["tgm"], settings_sha256=source_digest,
                     observation_mode="sport_case1_earlysteps_" + phase)
    restored, iteration = read_checkpoint(
        state_path, prepared.state, source_sha256=source["tgm"],
        settings_sha256=source_digest,
        observation_mode="sport_case1_earlysteps_" + phase)
    if (iteration != step or restored.positions != state.positions or
            restored.velocities != state.velocities or restored.forces != state.forces or
            restored.ramp != state.ramp or restored.damping != state.damping):
        raise ValueError(f"{stem} source state roundtrip differs")
    if len(contact) != COUNT or len(previous) != ACTIVE:
        raise ValueError(f"{stem} contact/history dimension")
    contact_path.write_bytes(vector_bytes(tuple((x,) for x in contact), 1))
    previous_path.write_bytes(vector_bytes(previous, 3))
    vectors = {field: digest(vector_bytes(getattr(state, field), 3))
               for field in FIELDS}
    return {"phase": phase, "completed_steps": step,
            "state_step_counter": state.step_counter,
            "global_scheduler_counter": history.counter,
            "ramp": state.ramp, "damping": state.damping,
            "combined_error_n": metric.combined_error,
            "mean_force_norm_n": metric.mean_force_norm,
            "maximum_force_norm_n": metric.maximum_force_norm,
            "vectors_sha256": vectors,
            "active_previous_force_sha256": digest(previous_path.read_bytes()),
            "contact_sha256": digest(contact_path.read_bytes()),
            "files": {path.name: digest(path.read_bytes())
                      for path in (state_path, contact_path, previous_path)}}


def capture(out: Path, *, points: tuple[int, ...] = POINTS) -> dict:
    if out.exists() or not points or tuple(sorted(set(points))) != points or points[-1] > 100:
        raise ValueError("Fresh output and ordered bounded points required")
    before, prepared, settings, history, display_counter, source, _ = _source_start(0)
    state, contact = _recompute(prepared, 0)
    if history.counter != 20000 or display_counter != 22:
        raise ValueError("Unexpected Case-1 source entry scheduler/display state")
    assembly = {**prepared.assembly_inputs,
                "bulk_topology": AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)}
    out.mkdir(parents=True)
    rows = []
    for step in range(1, points[-1] + 1):
        result = axisymmetric_step(
            state, assembly_inputs=assembly, gas=prepared.gas,
            step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
            previous_plane_magnitudes=contact, auto_damping=True,
            goal_load=settings["goal_load_n"], capture_stages=False,
            _validated=step > 1)
        state, contact = result.state, result.assembly.plane_magnitudes
        metric = completion_metric(
            state.forces[:ACTIVE], total_mass=before["total_mass"],
            full_state_count=COUNT, section_count=SECTIONS, axisymmetric=True)
        exit_row = (_snapshot(out, "exit", step, state, contact,
                              result.previous_forces, history, metric, source, prepared)
                    if step in points else None)
        update = adaptive_update(
            history, mean_force=metric.mean_force_norm, ramp=state.ramp,
            user_dt_multiplier=settings["step_factor"], round_to_int=round)
        history = update.history
        state = replace(state, ramp=update.ramp)
        if step in points:
            scheduled = _snapshot(out, "scheduled_model", step, state, contact,
                                  result.previous_forces, history, metric, source, prepared)
            rows.extend((exit_row, scheduled))
    report = {"schema": 1, "kind": "source_case1_earlysteps",
              "source_provenance": source,
              "capture_script_sha256": digest(Path(__file__).read_bytes()),
              "points": list(points), "rows": rows,
              "scope": ("Source exit after axisymmetric_step; scheduled_model after "
                        "modeled adaptive update, before next step. Native inter-call "
                        "UI getter force rewrites are not modeled; no native parity claim.")}
    report_path = out / "report.json"
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                           encoding="utf-8")
    manifest = {"schema": 1, "report_sha256": digest(report_path.read_bytes()),
                "files": {name: sha for row in rows for name, sha in row["files"].items()}}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n",
                                       encoding="utf-8")
    return report


def validate(out: Path) -> dict:
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    raw = (out / "report.json").read_bytes()
    if manifest.get("schema") != 1 or manifest.get("report_sha256") != digest(raw):
        raise ValueError("Case-1 early source report digest")
    report = json.loads(raw)
    expected_names = {name: sha for row in report["rows"]
                      for name, sha in row["files"].items()}
    if (report.get("schema") != 1 or report.get("kind") != "source_case1_earlysteps" or
            report.get("points") != sorted(set(report.get("points", []))) or
            len(report.get("rows", [])) != 2 * len(report["points"]) or
            manifest.get("files") != expected_names):
        raise ValueError("Case-1 early source report structure")
    for name, sha in expected_names.items():
        path = out / name
        if path.name != name or digest(path.read_bytes()) != sha:
            raise ValueError(f"Case-1 early source file digest: {name}")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = capture(args.out)
    validate(args.out)
    print(json.dumps({"points": result["points"],
                      "last_error_n": result["rows"][-1]["combined_error_n"],
                      "manifest_sha256": digest((args.out / "manifest.json").read_bytes())}))


if __name__ == "__main__":
    main()
