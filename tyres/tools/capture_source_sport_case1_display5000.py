"""Capture source Case-1 integration 5000 before/after display expansion.

This diagnostic branches only from an already verified step-4939 checkpoint.
It does not modify the main independent Case-1 series or its checkpoint.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from solve_sport_case1_bounded import _source_start, COUNT, ACTIVE, SECTIONS
from sport_case1_checkpoint import load as load_case1, save as save_case1
from tyres.reconstruction.qsa_automated import adaptive_update
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.reconstruction.qsa_display import update_axisymmetric_display


def _snapshot(out: Path, state, prepared, contact, history, steps,
              display_counter, rows, source) -> dict:
    save_case1(out, state, prepared.state, contact, history, steps,
               display_counter, rows, source=source, count=COUNT)
    restored = load_case1(out, prepared.state, expected_source=source, count=COUNT)
    if restored[3] != steps or restored[4] != display_counter:
        raise ValueError("Diagnostic checkpoint roundtrip differs")
    return {"folder": str(out), "steps": steps,
            "display_counter": display_counter,
            "manifest_sha256": hashlib.sha256((out / "manifest.json").read_bytes()).hexdigest(),
            "state_sha256": json.loads((out / "manifest.json").read_bytes())["state_sha256"]}


def capture(resume: Path, out_prefix: Path) -> dict:
    outputs = [out_prefix.with_name(out_prefix.name + suffix) for suffix in
               ("-4999.checkpoint", "-5000-pre.checkpoint", "-5000-post.checkpoint")]
    report_path = out_prefix.with_suffix(".json")
    if report_path.exists() or any(p.exists() for p in outputs):
        raise FileExistsError("Fresh diagnostic paths required")
    before, prepared, settings, _, _, source, _ = _source_start(0)
    state, contact, history, steps, display_counter, rows = load_case1(
        resume, prepared.state, expected_source=source, count=COUNT)
    if steps != 4939 or history.counter != 24939 or display_counter != 23:
        raise ValueError("Expected verified Case-1 step-4939/display-23 source")
    assembly = {**prepared.assembly_inputs,
                "bulk_topology": AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)}
    snapshots = []
    for _ in range(61):
        result = axisymmetric_step(
            state, assembly_inputs=assembly, gas=prepared.gas,
            step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
            previous_plane_magnitudes=contact, auto_damping=True,
            goal_load=settings["goal_load_n"], capture_stages=False,
            _validated=steps > 0)
        state, contact = result.state, result.assembly.plane_magnitudes
        steps += 1
        metric = completion_metric(
            state.forces[:ACTIVE], total_mass=before["total_mass"],
            full_state_count=COUNT, section_count=SECTIONS, axisymmetric=True)
        observation = adaptive_update(
            history, mean_force=metric.mean_force_norm, ramp=state.ramp,
            user_dt_multiplier=settings["step_factor"], round_to_int=round)
        history = observation.history
        state = replace(state, ramp=observation.ramp)
        if steps % 100 == 0:
            rows.append({"step": steps, "combined_error": metric.combined_error,
                         "threshold": metric.threshold,
                         "progress_percent": metric.progress_percent,
                         "ramp": state.ramp, "damping": state.damping,
                         "mean_force_norm": metric.mean_force_norm,
                         "maximum_force_norm": metric.maximum_force_norm,
                         "adaptive_history": asdict(history)})
        if steps == 4999:
            snapshots.append(_snapshot(outputs[0], state, prepared, contact,
                                       history, steps, display_counter, rows, source))
        if steps == 5000:
            if metric.complete:
                raise ValueError("Unexpected Case-1 completion at step 5000")
            pre = state
            snapshots.append(_snapshot(outputs[1], state, prepared, contact,
                                       history, steps, display_counter, rows, source))
            display = update_axisymmetric_display(
                state, symmetric=True, counter=display_counter,
                profile_count=49, layer_count=2, section_count=SECTIONS)
            if not display.expanded or display.counter != 24:
                raise ValueError("Expected display expansion at counter 24")
            state, display_counter = display.state, display.counter
            snapshots.append(_snapshot(outputs[2], state, prepared, contact,
                                       history, steps, display_counter, rows, source))
            changed_positions = sum(a != b for a, b in zip(pre.positions, state.positions))
            changed_velocities = sum(a != b for a, b in zip(pre.velocities, state.velocities))
            if pre.forces != state.forces:
                raise ValueError("Display expansion unexpectedly changed forces")
    report = {"source_case0_report_sha256": source["case0_report"],
              "source_case0_manifest_sha256": source["case0_checkpoint_manifest"],
              "resume_manifest_sha256": hashlib.sha256((resume / "manifest.json").read_bytes()).hexdigest(),
              "snapshots": snapshots,
              "changed_position_rows_at_display": changed_positions,
              "changed_velocity_rows_at_display": changed_velocities,
              "combined_error_at_5000_n": metric.combined_error,
              "damping_at_5000": state.damping,
              "max_active_speed_at_5000": max(math.sqrt(sum(x*x for x in v)) for v in state.velocities[:ACTIVE]),
              "scope": "Independent source Case-1 pre/post display; no native parity claim"}
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", type=Path, required=True)
    parser.add_argument("--out-prefix", type=Path, required=True)
    args = parser.parse_args()
    result = capture(args.resume, args.out_prefix)
    print(json.dumps({k: result[k] for k in
                      ("changed_position_rows_at_display", "changed_velocity_rows_at_display",
                       "combined_error_at_5000_n", "damping_at_5000")}))


if __name__ == "__main__":
    main()
