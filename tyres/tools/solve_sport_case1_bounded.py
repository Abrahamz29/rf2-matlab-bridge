"""Bounded independent Sport225 structural Case-1 source relaxation.

Case 1 starts from fresh TGM structure and carries Case-0's global scheduler,
display counter and ramp/damping. The linked native Case-1 entry has zero
pre-step axis-force recomputes; other counts remain diagnostic choices.
This script never emits a lookup record from an unfinished trajectory.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_combined_firststeps import decode_early
from pilot_sport_case1_from_case0 import NATIVE, _recompute
from predict_sport_case0_first4 import ACTIVE, COUNT, SECTIONS, _settings
from solve_sport_case0_bounded import BEFORE, BEFORE_SHA, EXE_SHA, PROBE_SHA, TGM
from sport_case0_checkpoint import load as load_case0, provenance as case0_provenance
from sport_case1_checkpoint import load as load_case1, provenance as case1_provenance, save as save_case1
from tyres.reconstruction.qsa_automated import adaptive_update, prepare_structural_test, structural_settings
from tyres.reconstruction.qsa_axisymmetric import assemble_axisymmetric, axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.reconstruction.qsa_display import update_axisymmetric_display
from tyres.reconstruction.tgm_input import load_tgm

CASE0_REPORT = ROOT / "tyres/output/reconstruction/sport225-case0-source-current-20261130.json"
CASE0_CHECKPOINT = CASE0_REPORT.with_suffix(".checkpoint")
LINKED_COMPARISON = ROOT / "tyres/output/reconstruction/sport225-case1-linked-current-source-comparison-20261130-2050.json"
MATCHED_DISPLAY = ROOT / "tyres/output/reconstruction/sport225-case1-intermediate-display-20261201-run2"
MATCHED_DISPLAY_MANIFEST_SHA = "82e2f7120c0480788a36a6dfe628ebd47e3b86eda1f044a1c86664bfda3bfd8a"
MATCHED_DISPLAY_OBSERVATION_SHA = "6d5e6a984fd4854022d157400f95eb38ad79dfbeeaaa43679f70e87f789d7d3d"


def refresh_display_getters(state, contact, *, assembly_inputs, gas):
    """Replay the two force-only UI getters after a 1000-step display update.

    Native Case-1 step 1000 changes 294 force rows between integration exit
    and the next integration call. Two consecutive assemblies at the fixed
    state reproduce all scheduled native force rows bitwise. No integration,
    rotation refresh, or scheduler update occurs in this boundary operation.
    """
    if not gas.fixed_pressure:
        raise ValueError("Sport225 display getter requires fixed gas pressure")
    for _ in range(2):
        result = assemble_axisymmetric(
            state.positions, state.velocities, state.masses,
            bulk_groups=state.bulk_groups, plane_offset=state.plane_offset,
            patch_force=state.patch_force, width_parameter=state.width_parameter,
            inner_pressure=gas.pressure_pa, refresh_rotations=False,
            capture_stages=False, existing_forces=state.forces,
            existing_plane_magnitudes=contact, _validated=True,
            **assembly_inputs)
        state = replace(state, forces=result.forces, bulk_groups=result.bulk_groups,
                        patch_force=result.feedback.patch_force,
                        width_parameter=result.feedback.width_parameter)
        contact = result.plane_magnitudes
    return state, contact


def _source_start(entry_recomputes: int):
    before_raw = BEFORE.read_bytes()
    before = json.loads(before_raw)
    model = load_tgm(TGM).require_valid()
    if (hashlib.sha256(before_raw).hexdigest() != BEFORE_SHA or
            model.sha256 != PROBE_SHA or before["source_sha256"] != EXE_SHA or
            before["tgm_sha256"] != PROBE_SHA):
        raise ValueError("Sport225 source/TGM/virgin snapshot identity differs")
    case0_report_raw = CASE0_REPORT.read_bytes()
    case0_report = json.loads(case0_report_raw)
    linked = json.loads(LINKED_COMPARISON.read_bytes())
    linked_identity = linked["identity"]
    if (case0_report["steps"] != 20000 or not case0_report["complete"] or
            case0_report["identity"] != {
                "snapshot_sha256": BEFORE_SHA, "tgm_sha256": PROBE_SHA,
                "executable_sha256": EXE_SHA} or
            linked["status"] != "observed_candidate_exact_force_contact" or
            linked["native_pre_step_force_calls"]["count"] != 0 or
            linked["selected_candidate"]["entry_recomputes"] != 0 or
            not linked["selected_candidate"]["exact_force_contact"] or
            linked_identity["source_case0_report_sha256"] != hashlib.sha256(case0_report_raw).hexdigest() or
            linked_identity["source_case0_checkpoint_manifest_sha256"] != hashlib.sha256(
                (CASE0_CHECKPOINT / "manifest.json").read_bytes()).hexdigest() or
            linked_identity["source_tgm_sha256"] != PROBE_SHA or
            linked_identity["source_exe_sha256"] != EXE_SHA):
        raise ValueError("Linked independent Case-0/Case-1 identity or observed entry differs")
    case0_settings = _settings(before, before["total_mass"], model.axes)
    case0_template = prepare_structural_test(model, case0_settings, axisymmetric=True)
    case0_source = case0_provenance(ROOT, BEFORE_SHA, PROBE_SHA, EXE_SHA)
    case0_state, _, history, case0_steps, case0_display, _ = load_case0(
        CASE0_CHECKPOINT, case0_template.state, expected_source=case0_source,
        count=COUNT)
    case0_metric = completion_metric(
        case0_state.forces[:ACTIVE], total_mass=before["total_mass"],
        full_state_count=COUNT, section_count=SECTIONS, axisymmetric=True)
    if (case0_steps != 20000 or history.counter != 20000 or
            not case0_metric.complete or
            case0_metric.combined_error != case0_report["latest"]["combined_error"]):
        raise ValueError("Case-0 checkpoint/report completion differs")
    condition = dict(gauge_pressure=model.axes["GaugePressure"][0],
                     temperature=model.axes["CarcassTemperature"][0],
                     rotation_squared=model.axes["RotationSquared"][0])
    settings, axisymmetric = structural_settings(
        case0_settings, test_index=1, total_mass=before["total_mass"], **condition)
    if not axisymmetric:
        raise AssertionError("Case 1 must use axisymmetric structure")
    settings.update(ramp=case0_state.ramp, damping=case0_state.damping)
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    if (prepared.state.positions != case0_template.state.positions or
            prepared.state.masses != case0_state.masses or
            prepared.state.step_counter != 0xffffffff or
            prepared.assembly_inputs["selected_force"] !=
            (before["total_mass"] * 40., 0., 0.)):
        raise ValueError("Fresh Case-1 TGM/force condition differs")
    native_before = json.loads((NATIVE / "before.json").read_bytes())
    native_meta = json.loads((NATIVE / "early-1-ranges.json").read_bytes())
    native_raw = (NATIVE / "early-1.bin").read_bytes()
    native = decode_early(native_meta, native_raw, native_before, 1)
    header_row = next(r for r in native_meta["ranges"] if r["label"] == "qsa_matrix_header")
    native_header = native_raw[header_row["offset"]:header_row["offset"]+header_row["size"]]
    if (native["step"] != 47999 or native["scheduler"]["counter"] != 68000 or
            native["total_mass_kg"] != before["total_mass"] or
            struct.unpack_from("<3d", native_header, 0xc8) !=
            prepared.assembly_inputs["selected_force"] or
            struct.unpack_from("<3d", native_header, 0xe0) != (0., 0., 0.) or
            struct.unpack_from("<d", native_header, 0x48)[0] != settings["gas"]["pressure_pa"] or
            struct.unpack_from("<d", native_header, 0x60)[0] != settings["carcass_temperature_k"]):
        raise ValueError("Native Case-1 return condition differs")
    # The independent Case-0 checkpoint retains 19, while the matched native
    # 20,000-step run observes 20 at Case-0 success and 22 at Case-1 entry.
    # Align to the measured entry value; 19 -> 22 is not a claim that one
    # native tick adds three. Neither 20 nor 22 triggers sector expansion.
    if case0_display != 19:
        raise ValueError("Unexpected completed Case-0 display counter")
    native_display_success_raw = (MATCHED_DISPLAY / "case0-success.json").read_bytes()
    native_display_entry_raw = (MATCHED_DISPLAY / "case1-entry-ranges.json").read_bytes()
    native_display_manifest_raw = (MATCHED_DISPLAY / "manifest.json").read_bytes()
    native_display_observation_raw = (MATCHED_DISPLAY / "observation.json").read_bytes()
    native_display_before = json.loads((MATCHED_DISPLAY / "before.json").read_bytes())
    native_display_success = json.loads(native_display_success_raw)
    native_display_entry = json.loads(native_display_entry_raw)
    native_display_observation = json.loads(native_display_observation_raw)
    if (native_display_before["source_sha256"] != EXE_SHA or
            native_display_before["tgm_sha256"] != PROBE_SHA or
            hashlib.sha256(native_display_manifest_raw).hexdigest() !=
            MATCHED_DISPLAY_MANIFEST_SHA or
            hashlib.sha256(native_display_observation_raw).hexdigest() !=
            MATCHED_DISPLAY_OBSERVATION_SHA or
            native_display_observation["case0_completed_steps"] != 20000 or
            native_display_observation["case0_success_display_counter"] != 20 or
            native_display_observation["case1_entry_display_counter"] != 22 or
            native_display_success["step"] != 19999 or
            native_display_success["scheduler"]["counter"] != 20000 or
            native_display_success["display_counter"] != 20 or
            native_display_entry["test_id"] != 1 or
            native_display_entry["display_counter"] != 22 or
            native_display_success["qsa"] != native_display_entry["qsa"] or
            native_display_success["controller"] != native_display_entry["controller"] or
            native_display_success["thread"] != native_display_entry["thread"] or
            hashlib.sha256((MATCHED_DISPLAY / "case0-success.bin").read_bytes()).hexdigest()
            != native_display_success["sha256"] or
            hashlib.sha256((MATCHED_DISPLAY / "case1-entry.bin").read_bytes()).hexdigest()
            != native_display_entry["sha256"]):
        raise ValueError("Matched 20,000-step native display transition differs")
    display_start = native_display_entry["display_counter"]
    source = case1_provenance(
        ROOT, BEFORE_SHA, PROBE_SHA, EXE_SHA,
        hashlib.sha256(case0_report_raw).hexdigest(),
        hashlib.sha256((CASE0_CHECKPOINT / "manifest.json").read_bytes()).hexdigest(),
        entry_recomputes, display_start)
    source["display_transition"] = {
        "source_case0_checkpoint": case0_display,
        "native_case0_success": native_display_success["display_counter"],
        "native_case1_entry": display_start,
        "native_capture_manifest_sha256": MATCHED_DISPLAY_MANIFEST_SHA,
        "native_capture_observation_sha256": MATCHED_DISPLAY_OBSERVATION_SHA,
        "native_success_metadata_sha256": hashlib.sha256(native_display_success_raw).hexdigest(),
        "native_entry_metadata_sha256": hashlib.sha256(native_display_entry_raw).hexdigest(),
        "native_capture": MATCHED_DISPLAY.relative_to(ROOT).as_posix(),
    }
    return before, prepared, settings, history, display_start, source, native


def run(out: Path, checkpoint_out: Path, *, resume: Path | None,
        entry_recomputes: int,
        seconds: float, max_steps: int) -> dict:
    if (out.exists() or checkpoint_out.exists() or
            not 1. <= seconds <= 300. or
            type(max_steps) is not int or not 1 <= max_steps <= 60000 or
            type(entry_recomputes) is not int or not 0 <= entry_recomputes <= 3):
        raise ValueError("Fresh outputs and bounded Case-1 controls required")
    started = monotonic()
    before, prepared, settings, history, display_start, source, native = _source_start(
        entry_recomputes)
    if resume is None:
        state, contact = _recompute(prepared, entry_recomputes)
        steps, display_counter, rows = 0, display_start, []
    else:
        state, contact, history, steps, display_counter, rows = load_case1(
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
            _validated=steps > 0)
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
        if steps == 1 or steps % 100 == 0:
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
            display = update_axisymmetric_display(
                state, symmetric=True, counter=display_counter,
                profile_count=49, layer_count=2, section_count=SECTIONS)
            state, display_counter = display.state, display.counter
            state, contact = refresh_display_getters(
                state, contact, assembly_inputs=assembly, gas=prepared.gas)
    if steps == 0:
        raise ValueError("Case-1 time budget expired before a source step")
    save_case1(checkpoint_out, state, prepared.state, contact, history, steps,
               display_counter, rows, source=source, count=COUNT)
    restored = load_case1(checkpoint_out, prepared.state,
                          expected_source=source, count=COUNT)
    if restored[3] != steps or restored[4] != display_counter:
        raise ValueError("Case-1 checkpoint readback differs")
    metric = completion_metric(
        state.forces[:ACTIVE], total_mass=before["total_mass"],
        full_state_count=COUNT, section_count=SECTIONS, axisymmetric=True)
    completed = bool(steps % 1000 == 0 and metric.complete)
    report = {"identity": {"snapshot_sha256": BEFORE_SHA,
                           "tgm_sha256": PROBE_SHA,
                           "executable_sha256": EXE_SHA,
                           "case0_report_sha256": source["case0_report"],
                           "case0_manifest_sha256": source["case0_checkpoint_manifest"],
                           "native_case1_packet_sha256": native["packet_sha256"]},
              "entry_recomputes": entry_recomputes,
              "entry_recomputes_status": (
                  "observed in linked native Case-1 entry" if entry_recomputes == 0
                  else "diagnostic alternative, differs from linked native Case-1 entry"),
              "display_start": display_start,
              "steps": steps, "global_scheduler_counter": history.counter,
              "complete": completed, "latest": asdict(metric), "trend": rows,
              "elapsed_seconds": monotonic() - started,
              "checkpoint_manifest_sha256": hashlib.sha256(
                  (checkpoint_out / "manifest.json").read_bytes()).hexdigest(),
              "scope": "Independent source Case 1 from completed source Case 0; no same-step native Case-1 parity"}
    out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                   encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--checkpoint-out", type=Path, required=True)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--entry-recomputes", type=int, default=0)
    parser.add_argument("--seconds", type=float, default=240.)
    parser.add_argument("--max-steps", type=int, default=60000)
    args = parser.parse_args()
    result = run(args.out, args.checkpoint_out, resume=args.resume,
                 entry_recomputes=args.entry_recomputes,
                 seconds=args.seconds, max_steps=args.max_steps)
    print(json.dumps({"steps": result["steps"],
                      "global_scheduler_counter": result["global_scheduler_counter"],
                      "complete": result["complete"],
                      "error": result["latest"]["combined_error"],
                      "elapsed_seconds": result["elapsed_seconds"]}))


if __name__ == "__main__":
    main()
