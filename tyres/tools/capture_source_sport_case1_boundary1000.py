"""Bounded source Case-1 phase capture around completed steps 999-1001.

This follows solve_sport_case1_bounded.py from an independent Case-0 source
checkpoint, including the controller display update after step 1000. The
optional getter refresh observes the corrected controller boundary.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_source_sport_case1_earlysteps import _snapshot, digest  # noqa: E402
from pilot_sport_case1_from_case0 import _recompute  # noqa: E402
from solve_sport_case1_bounded import _source_start, refresh_display_getters, COUNT, ACTIVE, SECTIONS  # noqa: E402
from tyres.reconstruction.qsa_automated import adaptive_update  # noqa: E402
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step  # noqa: E402
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.qsa_display import update_axisymmetric_display  # noqa: E402

POINTS = (999, 1000, 1001)


def capture(out: Path, *, getter_refresh: bool = False) -> dict:
    if out.exists():
        raise FileExistsError("Fresh boundary output required")
    before, prepared, settings, history, display_counter, source, _ = _source_start(0)
    state, contact = _recompute(prepared, 0)
    if history.counter != 20000 or display_counter != 22:
        raise ValueError("Unexpected Case-1 source entry")
    assembly = {**prepared.assembly_inputs,
                "bulk_topology": AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)}
    out.mkdir(parents=True)
    rows = []
    display_transition = None
    for step in range(1, POINTS[-1] + 1):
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
        if step in POINTS:
            row = _snapshot(out, "exit", step, state, contact,
                            result.previous_forces, history, metric, source, prepared)
            row["display_counter"] = display_counter
            rows.append(row)
        update = adaptive_update(
            history, mean_force=metric.mean_force_norm, ramp=state.ramp,
            user_dt_multiplier=settings["step_factor"], round_to_int=round)
        history = update.history
        state = replace(state, ramp=update.ramp)
        if step in POINTS:
            row = _snapshot(out, "scheduled_model", step, state, contact,
                            result.previous_forces, history, metric, source, prepared)
            row["display_counter"] = display_counter
            rows.append(row)
        if step % 1000 == 0:
            if metric.complete:
                raise ValueError("Unexpected Case-1 completion at first display update")
            previous = state
            counter_before = display_counter
            display = update_axisymmetric_display(
                state, symmetric=True, counter=display_counter,
                profile_count=49, layer_count=2, section_count=SECTIONS)
            state, display_counter = display.state, display.counter
            if getter_refresh:
                state, contact = refresh_display_getters(
                    state, contact, assembly_inputs=assembly, gas=prepared.gas)
                metric = completion_metric(
                    state.forces[:ACTIVE], total_mass=before["total_mass"],
                    full_state_count=COUNT, section_count=SECTIONS,
                    axisymmetric=True)
            display_transition = {
                "completed_steps": step, "counter_before": counter_before,
                "counter_after": display_counter, "expanded": display.expanded,
                "changed_position_rows": sum(a != b for a, b in zip(previous.positions, state.positions)),
                "changed_velocity_rows": sum(a != b for a, b in zip(previous.velocities, state.velocities)),
                "changed_force_rows": sum(a != b for a, b in zip(previous.forces, state.forces)),
            }
            row = _snapshot(out, "after_display_model", step, state, contact,
                            result.previous_forces, history, metric, source, prepared)
            row["display_counter"] = display_counter
            rows.append(row)
    if display_transition is None or display_transition["counter_after"] != 23:
        raise ValueError("First display update was not observed")
    report = {"schema": 1, "kind": "source_case1_boundary1000",
              "source_provenance": source,
              "getter_refresh": getter_refresh,
              "capture_script_sha256": digest(Path(__file__).read_bytes()),
              "points": list(POINTS), "rows": rows,
              "display_transition": display_transition,
              "scope": ("Source integration exit, modeled scheduler, then first "
                        "controller display update and optional two force-only "
                        "UI getter refreshes.")}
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
    report_path = out / "report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    if (manifest.get("schema") != 1 or
            manifest.get("report_sha256") != digest(report_path.read_bytes()) or
            report.get("kind") != "source_case1_boundary1000" or
            report.get("points") != list(POINTS) or len(report.get("rows", [])) != 7 or
            [row["phase"] for row in report["rows"]] !=
            ["exit", "scheduled_model", "exit", "scheduled_model",
             "after_display_model", "exit", "scheduled_model"]):
        raise ValueError("Boundary report identity/phase order")
    expected = {name: sha for row in report["rows"] for name, sha in row["files"].items()}
    if manifest.get("files") != expected:
        raise ValueError("Boundary manifest contents")
    for name, sha in expected.items():
        if Path(name).name != name or digest((out / name).read_bytes()) != sha:
            raise ValueError(f"Boundary artifact digest: {name}")
    display_start = report["source_provenance"]["display_start"]
    if (display_start not in (19, 20, 22) or
            report["display_transition"]["counter_before"] != display_start or
            report["display_transition"]["counter_after"] != display_start + 1 or
            report["display_transition"]["expanded"]):
        raise ValueError("Boundary display counter")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--getter-refresh", action="store_true")
    args = parser.parse_args()
    report = capture(args.out, getter_refresh=args.getter_refresh)
    validate(args.out)
    print(json.dumps({"points": report["points"],
                      "display": report["display_transition"],
                      "manifest_sha256": hashlib.sha256((args.out / "manifest.json").read_bytes()).hexdigest()}))


if __name__ == "__main__":
    main()
