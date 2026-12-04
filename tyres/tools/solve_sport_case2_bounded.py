"""Bounded, resumable independent source relaxation for Sport225 Case 2.

Starts from the validated source-only first scheduled step. A partial run
does not constitute a structural lookup record or a complete matrix cell.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_source_sport_case2_firststep import ENTRY, load_entry, sha  # noqa: E402
from solve_sport_case1_bounded import ACTIVE, COUNT, SECTIONS, refresh_display_getters  # noqa: E402
from sport_case2_checkpoint import load, provenance, save  # noqa: E402
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update  # noqa: E402
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step  # noqa: E402
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.qsa_display import update_axisymmetric_display  # noqa: E402

FIRSTSTEP = ROOT / "tyres/output/reconstruction/sport225-case2-source-firststep-20261201"
DISPLAY_START = 71


def _start(entry: Path, firststep: Path):
    before, prepared, settings, _, _, entry_manifest, _ = load_entry(entry)
    manifest = json.loads((firststep / "manifest.json").read_text())
    report = json.loads((firststep / "report.json").read_text())
    if (manifest.get("schema") != 1 or report.get("kind") != "sport_case2_source_firststep" or
            manifest.get("report_sha256") != sha(firststep / "report.json") or
            report.get("source_entry_manifest_sha256") != sha(entry / "manifest.json") or
            report.get("source_entry_control_sha256") != sha(entry / "control.json") or
            report.get("source_entry_bulk_sha256") != sha(entry / "bulk.jsonl.gz") or
            [row["phase"] for row in report["rows"]] != ["enter", "exit", "scheduled"] or
            report["rows"][-1]["global_scheduler_counter"] != 68001 or
            report["rows"][-1]["state_step_counter"] != 0):
        raise ValueError("Case-2 source first-step provenance/control")
    for name, digest in manifest["files"].items():
        if sha(firststep / name) != digest:
            raise ValueError(f"Case-2 first-step file hash: {name}")
    row = report["rows"][-1]
    state_path = firststep / "step00001-scheduled.state.json.gz"
    from tyres.tools.run_qsa_relaxation import read_checkpoint
    state, steps = read_checkpoint(
        state_path, prepared.state,
        source_sha256=entry_manifest["provenance"]["tgm_sha256"],
        settings_sha256=report["source_entry_manifest_sha256"],
        observation_mode="sport_case2_firststep_scheduled")
    if steps != 1 or state.step_counter != 0:
        raise ValueError("Case-2 source first-step state counter")
    contact_raw = (firststep / "step00001-scheduled.contact.f64le").read_bytes()
    if len(contact_raw) != COUNT * 8:
        raise ValueError("Case-2 source first-step contact size")
    contact = struct.unpack(f"<{COUNT}d", contact_raw)
    history = AdaptiveHistory(**row["adaptive_history"])
    if (state.ramp != row["ramp"] or state.damping != row["damping"] or
            history.counter != 68001):
        raise ValueError("Case-2 source first-step scheduled control")
    source = provenance(ROOT, entry / "manifest.json", firststep / "manifest.json",
                        entry_manifest["provenance"]["tgm_sha256"],
                        entry_manifest["provenance"]["executable_sha256"])
    return before, prepared, settings, state, contact, history, source, row


def run(out: Path, checkpoint_out: Path, *, resume: Path | None,
        seconds: float, max_steps: int, entry: Path = ENTRY,
        firststep: Path = FIRSTSTEP) -> dict:
    if (out.exists() or checkpoint_out.exists() or
            not 1. <= seconds <= 600. or
            type(max_steps) is not int or not 2 <= max_steps <= 60000):
        raise ValueError("Fresh outputs and bounded Case-2 controls required")
    started = monotonic()
    before, prepared, settings, initial_state, initial_contact, initial_history, source, first_row = _start(entry, firststep)
    if resume is None:
        state, contact, history = initial_state, initial_contact, initial_history
        steps, display_counter = 1, DISPLAY_START
        rows = [{"step": 1, **first_row["computed_convergence"],
                 "ramp": state.ramp, "damping": state.damping,
                 "adaptive_history": asdict(history)}]
    else:
        state, contact, history, steps, display_counter, rows = load(
            resume, prepared.state, expected_source=source, count=COUNT)
    assembly = {**prepared.assembly_inputs,
                "bulk_topology": AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)}
    last_metric = None
    while steps < max_steps and monotonic() - started < seconds:
        result = axisymmetric_step(
            state, assembly_inputs=assembly, gas=prepared.gas,
            step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
            previous_plane_magnitudes=contact, auto_damping=True,
            goal_load=settings["goal_load_n"], capture_stages=False,
            _validated=True)
        state, contact = result.state, result.assembly.plane_magnitudes
        steps += 1
        last_metric = completion_metric(
            state.forces[:ACTIVE], total_mass=before["total_mass"],
            full_state_count=COUNT, section_count=SECTIONS, axisymmetric=True)
        observation = adaptive_update(
            history, mean_force=last_metric.mean_force_norm, ramp=state.ramp,
            user_dt_multiplier=settings["step_factor"], round_to_int=round)
        history = observation.history
        state = replace(state, ramp=observation.ramp)
        if steps % 100 == 0:
            rows.append({"step": steps, "combined_error": last_metric.combined_error,
                         "threshold": last_metric.threshold,
                         "progress_percent": last_metric.progress_percent,
                         "ramp": state.ramp, "damping": state.damping,
                         "mean_force_norm": last_metric.mean_force_norm,
                         "maximum_force_norm": last_metric.maximum_force_norm,
                         "adaptive_history": asdict(history)})
        if steps % 1000 == 0:
            if last_metric.complete:
                break
            # Case-2 display/getter behavior after step 1 has not been captured.
            # This is the Case-1 policy carried as a source-only hypothesis.
            display = update_axisymmetric_display(
                state, symmetric=True, counter=display_counter,
                profile_count=49, layer_count=2, section_count=SECTIONS)
            state, display_counter = display.state, display.counter
            state, contact = refresh_display_getters(
                state, contact, assembly_inputs=assembly, gas=prepared.gas)
    if steps == 1:
        raise ValueError("Case-2 time budget expired before a new source step")
    save(checkpoint_out, state, prepared.state, contact, history, steps,
         display_counter, rows, source=source, count=COUNT)
    restored = load(checkpoint_out, prepared.state, expected_source=source, count=COUNT)
    if restored[3] != steps or restored[4] != display_counter:
        raise ValueError("Case-2 checkpoint readback differs")
    metric = completion_metric(
        state.forces[:ACTIVE], total_mass=before["total_mass"],
        full_state_count=COUNT, section_count=SECTIONS, axisymmetric=True)
    completed = bool(steps % 1000 == 0 and metric.complete)
    report = {"schema": 1, "kind": "sport_case2_source_bounded",
              "identity": {"entry_manifest_sha256": source["entry_manifest_sha256"],
                           "firststep_manifest_sha256": source["firststep_manifest_sha256"],
                           "tgm_sha256": source["tgm"],
                           "executable_sha256": source["executable"]},
              "steps": steps, "global_scheduler_counter": history.counter,
              "display_counter": display_counter,
              "complete": completed, "latest": asdict(metric), "trend": rows,
              "elapsed_seconds": monotonic() - started,
              "checkpoint_manifest_sha256": sha(checkpoint_out / "manifest.json"),
              "display_getter_policy": "unverified Case-1 carryover at every 1000-step boundary; no matched native Case-2 packet after first step",
              "scope": "Independent source Case 2 from validated source first step; partial trajectory is not a lookup matrix cell"}
    out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                   encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--checkpoint-out", type=Path, required=True)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--seconds", type=float, default=240.)
    parser.add_argument("--max-steps", type=int, default=60000)
    parser.add_argument("--entry", type=Path, default=ENTRY)
    parser.add_argument("--firststep", type=Path, default=FIRSTSTEP)
    args = parser.parse_args()
    report = run(args.out, args.checkpoint_out, resume=args.resume,
                 seconds=args.seconds, max_steps=args.max_steps,
                 entry=args.entry, firststep=args.firststep)
    print(json.dumps({"steps": report["steps"],
                      "global_scheduler_counter": report["global_scheduler_counter"],
                      "complete": report["complete"],
                      "error": report["latest"]["combined_error"],
                      "elapsed_seconds": report["elapsed_seconds"]}))


if __name__ == "__main__":
    main()
