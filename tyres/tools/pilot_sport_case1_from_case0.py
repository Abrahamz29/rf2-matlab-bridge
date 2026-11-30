"""Bounded independent Sport225 structural Case-1 source pilot.

Case 1 rebuilds its nodes from the TGM. Only global adaptive history and
ramp/damping pass from the independently solved Case-0 checkpoint. The count
of pre-integration force recomputes for Case 1 is not observed, so it is an
explicit diagnostic parameter rather than an assumed native fact.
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
from predict_sport_case0_first4 import ACTIVE, COUNT, SECTIONS, _settings
from solve_sport_case0_bounded import BEFORE, BEFORE_SHA, EXE_SHA, PROBE_SHA, TGM
from sport_case0_checkpoint import load as load_checkpoint, provenance
from tyres.reconstruction.qsa_automated import (
    adaptive_update, prepare_structural_test, structural_settings,
)
from tyres.reconstruction.qsa_axisymmetric import assemble_axisymmetric, axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.reconstruction.tgm_input import load_tgm


CASE0_REPORT = ROOT / "tyres/output/reconstruction/sport225-case0-corrected-extended-20261130.json"
CASE0_CHECKPOINT = CASE0_REPORT.with_suffix(".checkpoint")
NATIVE = ROOT / "tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568"


def _recompute(prepared, count: int):
    state, magnitudes = prepared.state, prepared.plane_magnitudes
    for _ in range(count):
        assembly = assemble_axisymmetric(
            state.positions, state.velocities, state.masses,
            bulk_groups=state.bulk_groups, plane_offset=state.plane_offset,
            patch_force=state.patch_force, width_parameter=state.width_parameter,
            inner_pressure=prepared.gas.pressure_pa, refresh_rotations=False,
            capture_stages=False, existing_forces=state.forces,
            existing_plane_magnitudes=magnitudes, **prepared.assembly_inputs)
        state = replace(state, forces=assembly.forces,
                        bulk_groups=assembly.bulk_groups)
        magnitudes = assembly.plane_magnitudes
    return state, magnitudes


def pilot(*, entry_recomputes: int, steps: int) -> dict:
    if type(entry_recomputes) is not int or not 0 <= entry_recomputes <= 3:
        raise ValueError("entry_recomputes must be 0..3")
    if type(steps) is not int or not 1 <= steps <= 32:
        raise ValueError("bounded Case-1 pilot requires 1..32 steps")
    started = monotonic()
    model = load_tgm(TGM).require_valid()
    before_raw = BEFORE.read_bytes()
    before = json.loads(before_raw)
    if (hashlib.sha256(before_raw).hexdigest() != BEFORE_SHA or
            model.sha256 != PROBE_SHA or before["source_sha256"] != EXE_SHA):
        raise ValueError("Sport225 TGM/virgin native identity differs")
    case0_report_raw = CASE0_REPORT.read_bytes()
    case0_report = json.loads(case0_report_raw)
    if (case0_report["steps"] != 20000 or not case0_report["complete"] or
            case0_report["latest"]["combined_error"] >
            case0_report["latest"]["threshold"] or
            case0_report["identity"] != {
                "snapshot_sha256": BEFORE_SHA, "tgm_sha256": PROBE_SHA,
                "executable_sha256": EXE_SHA}):
        raise ValueError("Independent Case-0 source completion required")
    case0_settings = _settings(before, before["total_mass"], model.axes)
    case0_template = prepare_structural_test(model, case0_settings, axisymmetric=True)
    old_provenance = provenance(ROOT, BEFORE_SHA, PROBE_SHA, EXE_SHA)
    case0_state, _, history, case0_steps, display_counter, _ = load_checkpoint(
        CASE0_CHECKPOINT, case0_template.state,
        expected_source=old_provenance, count=COUNT)
    if case0_steps != 20000 or history.counter != 20000:
        raise ValueError("Case-0 checkpoint chronology differs")
    case0_metric = completion_metric(
        case0_state.forces[:ACTIVE], total_mass=before["total_mass"],
        full_state_count=COUNT, section_count=SECTIONS, axisymmetric=True)
    if (case0_metric.combined_error != case0_report["latest"]["combined_error"] or
            not case0_metric.complete):
        raise ValueError("Case-0 checkpoint and completed report differ")
    initial_history = asdict(history)
    condition = dict(gauge_pressure=model.axes["GaugePressure"][0],
                     temperature=model.axes["CarcassTemperature"][0],
                     rotation_squared=model.axes["RotationSquared"][0])
    settings, axisymmetric = structural_settings(
        case0_settings, test_index=1, total_mass=before["total_mass"], **condition)
    if not axisymmetric:
        raise AssertionError("Structural Case 1 must be axisymmetric")
    settings.update(ramp=case0_state.ramp, damping=case0_state.damping)
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    if (prepared.state.positions != case0_template.state.positions or
            prepared.state.masses != case0_state.masses or
            prepared.assembly_inputs["selected_force"] != (before["total_mass"]*40., 0., 0.) or
            prepared.state.step_counter != 0xffffffff):
        raise ValueError("Fresh Case-1 initialization differs from structural rule")
    native_before = json.loads((NATIVE / "before.json").read_bytes())
    native_meta = json.loads((NATIVE / "early-1-ranges.json").read_bytes())
    native_raw = (NATIVE / "early-1.bin").read_bytes()
    native = decode_early(native_meta, native_raw, native_before, 1)
    native_header_row = next(r for r in native_meta["ranges"] if r["label"] == "qsa_matrix_header")
    native_header = native_raw[native_header_row["offset"]:native_header_row["offset"]+native_header_row["size"]]
    native_selected_force = struct.unpack_from("<3d", native_header, 0xc8)
    native_selected_torque = struct.unpack_from("<3d", native_header, 0xe0)
    if (native["step"] != 47999 or native["scheduler"]["counter"] != 68000 or
            native["total_mass_kg"] != before["total_mass"] or
            native_selected_force != prepared.assembly_inputs["selected_force"] or
            native_selected_torque != (0., 0., 0.)):
        raise ValueError("Native Case-1 return condition differs")
    state, contact = _recompute(prepared, entry_recomputes)
    topology = AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)
    assembly = {**prepared.assembly_inputs, "bulk_topology": topology}
    rows = []
    for offset in range(steps):
        result = axisymmetric_step(
            state, assembly_inputs=assembly, gas=prepared.gas,
            step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
            previous_plane_magnitudes=contact, auto_damping=True,
            goal_load=settings["goal_load_n"], capture_stages=False,
            _validated=offset > 0)
        state, contact = result.state, result.assembly.plane_magnitudes
        metric = completion_metric(state.forces[:ACTIVE],
                                   total_mass=before["total_mass"],
                                   full_state_count=COUNT,
                                   section_count=SECTIONS, axisymmetric=True)
        observation = adaptive_update(
            history, mean_force=metric.mean_force_norm, ramp=state.ramp,
            user_dt_multiplier=settings["step_factor"], round_to_int=round)
        history = observation.history
        state = replace(state, ramp=observation.ramp)
        rows.append({"step": offset+1, "combined_error": metric.combined_error,
                     "ramp": state.ramp, "damping": state.damping,
                     "adaptive_history": asdict(history),
                     "node0_position": state.positions[0],
                     "node0_velocity": state.velocities[0],
                     "force_sha256": hashlib.sha256(b"".join(
                         struct.pack("<3d", *v) for v in state.forces)).hexdigest()})
    return {"source_tgm_sha256": model.sha256,
            "case0_report_sha256": hashlib.sha256(case0_report_raw).hexdigest(),
            "case0_manifest_sha256": hashlib.sha256((CASE0_CHECKPOINT/"manifest.json").read_bytes()).hexdigest(),
            "native_case1_packet_sha256": native["packet_sha256"],
            "entry_recomputes": entry_recomputes,
            "entry_recomputes_status": "explicit unverified Case-1 diagnostic parameter",
            "case0_steps": case0_steps, "case0_display_counter": display_counter,
            "case1_fresh_geometry": True,
            "case1_selected_force_x": prepared.assembly_inputs["selected_force"][0],
            "native_selected_force": native_selected_force,
            "native_selected_torque": native_selected_torque,
            "case1_initial_ramp": settings["ramp"],
            "case1_initial_damping": settings["damping"],
            "case1_initial_scheduler": initial_history,
            "rows": rows, "elapsed_seconds": monotonic()-started,
            "scope": "Source-only early Case-1 pilot; native return validates condition and eventual step count, not same-step parity."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entry-recomputes", type=int, required=True)
    parser.add_argument("--steps", type=int, default=4)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = pilot(entry_recomputes=args.entry_recomputes, steps=args.steps)
    if args.out:
        if args.out.exists():
            parser.error("Fresh output path required")
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({"steps": len(report["rows"]),
                      "first_error": report["rows"][0]["combined_error"],
                      "last_error": report["rows"][-1]["combined_error"],
                      "scheduler_counter": report["rows"][-1]["adaptive_history"]["counter"]}))


if __name__ == "__main__":
    main()
