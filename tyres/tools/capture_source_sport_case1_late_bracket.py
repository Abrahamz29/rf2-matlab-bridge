"""Replay validated Sport225 Case-1 source state through the native late bracket."""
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

from solve_sport_case1_bounded import (  # noqa: E402
    _source_start, refresh_display_getters, COUNT, ACTIVE, SECTIONS,
)
from sport_case1_checkpoint import load as load_case1  # noqa: E402
from tyres.tools.run_qsa_relaxation import write_checkpoint  # noqa: E402
from tyres.reconstruction.qsa_automated import adaptive_update  # noqa: E402
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step  # noqa: E402
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.qsa_display import update_axisymmetric_display  # noqa: E402

START = ROOT / "tyres/output/reconstruction/sport225-case1-counter22-to-success-20261201/segment-01-target-10000.checkpoint"
POINTS = (10000, 10001, 10100, 11000, 12000, 14000, 16000, 18000)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_phase(out: Path, step: int, phase: str, state, contact, previous,
               history, metric, display_counter: int, source: dict) -> dict:
    stem = f"step{step:05d}-{phase}"
    path = out / f"{stem}.state.json.gz"
    provenance_hash = hashlib.sha256(json.dumps(source, sort_keys=True,
                                                 separators=(",", ":")).encode()).hexdigest()
    write_checkpoint(path, state, iteration=step, source_sha256=source["tgm"],
                     settings_sha256=provenance_hash,
                     observation_mode="sport_case1_late_" + phase)
    contact_path = out / f"{stem}.contact.f64le"
    previous_path = out / f"{stem}.active-previous-force.f64le"
    contact_path.write_bytes(struct.pack(f"<{COUNT}d", *contact))
    previous_path.write_bytes(b"".join(struct.pack("<3d", *v) for v in previous))
    return {
        "step": step, "phase": phase, "global_scheduler_counter": history.counter,
        "adaptive_history": asdict(history), "display_counter": display_counter,
        "ramp": state.ramp, "damping": state.damping,
        "state_step_counter": state.step_counter,
        "combined_error_n": metric.combined_error,
        "mean_force_norm_n": metric.mean_force_norm,
        "maximum_force_norm_n": metric.maximum_force_norm,
        "files": {p.name: sha(p) for p in (path, contact_path, previous_path)},
    }


def capture(out: Path, start: Path = START) -> dict:
    if out.exists():
        raise ValueError("Fresh output folder required")
    before, prepared, settings, _, _, source, _ = _source_start(0)
    state, contact, history, steps, display_counter, _ = load_case1(
        start, prepared.state, expected_source=source, count=COUNT)
    if steps != 7616 or history.counter != 20000 + steps or display_counter != 29:
        raise ValueError("Validated source start point changed")
    assembly = {**prepared.assembly_inputs,
                "bulk_topology": AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)}
    out.mkdir(parents=True)
    rows = []
    for step in range(steps + 1, POINTS[-1] + 1):
        result = axisymmetric_step(
            state, assembly_inputs=assembly, gas=prepared.gas,
            step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
            previous_plane_magnitudes=contact, auto_damping=True,
            goal_load=settings["goal_load_n"], capture_stages=False, _validated=True)
        state, contact = result.state, result.assembly.plane_magnitudes
        metric = completion_metric(state.forces[:ACTIVE], total_mass=before["total_mass"],
                                   full_state_count=COUNT, section_count=SECTIONS,
                                   axisymmetric=True)
        if step in POINTS:
            rows.append(save_phase(out, step, "exit", state, contact,
                                   result.previous_forces, history, metric,
                                   display_counter, source))
        update = adaptive_update(history, mean_force=metric.mean_force_norm,
                                 ramp=state.ramp, user_dt_multiplier=settings["step_factor"],
                                 round_to_int=round)
        history = update.history
        state = replace(state, ramp=update.ramp)
        if step % 1000 == 0:
            if metric.complete:
                raise ValueError(f"Source reached completion unexpectedly at {step}")
            display = update_axisymmetric_display(
                state, symmetric=True, counter=display_counter,
                profile_count=49, layer_count=2, section_count=SECTIONS)
            state, display_counter = display.state, display.counter
            state, contact = refresh_display_getters(
                state, contact, assembly_inputs=assembly, gas=prepared.gas)
        if step in POINTS:
            metric_scheduled = completion_metric(
                state.forces[:ACTIVE], total_mass=before["total_mass"],
                full_state_count=COUNT, section_count=SECTIONS, axisymmetric=True)
            rows.append(save_phase(out, step, "scheduled", state, contact,
                                   result.previous_forces, history, metric_scheduled,
                                   display_counter, source))
            print(json.dumps({"step": step, "error_n": metric_scheduled.combined_error,
                              "display": display_counter}), flush=True)
    report = {"schema": 1, "kind": "source_sport_case1_late_bracket",
              "start_checkpoint_manifest_sha256": sha(start / "manifest.json"),
              "source_provenance": source, "points": POINTS, "rows": rows}
    report_path = out / "report.json"
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    (out / "manifest.json").write_text(json.dumps({
        "schema": 1, "report_sha256": sha(report_path),
        "files": {name: digest for row in rows for name, digest in row["files"].items()},
    }, indent=2) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--start", type=Path, default=START)
    args = parser.parse_args()
    capture(args.out, args.start)


if __name__ == "__main__":
    main()
