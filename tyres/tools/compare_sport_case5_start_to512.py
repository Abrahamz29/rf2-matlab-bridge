"""Cross-run Sport225 case-5 start→512 source replay with a wall-time gate.

The start is native PID41896 and the target is an independent PID30684 run.
Without a matching integration epoch this is diagnostic, even when values match.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]
from capture_rf2_qsa_matrix import digest
from capture_rf2_sport_patch_rotation_refresh import validate_packets as validate_512
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA
from compare_sport_patch_first_force import _phase, _vectors
from compare_sport_patch_source_start import _equal
from compare_sport_step512_to538 import _controls
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.qsa_step import nonaxisymmetric_step
from tyres.reconstruction.tgm_input import load_tgm
from qsa_replay_checkpoint import load as load_checkpoint, save as save_checkpoint, source_digest

COUNT = 11956


def _globals(raw: bytes) -> AdaptiveHistory:
    return AdaptiveHistory(struct.unpack_from("<I", raw, 0x18)[0],
                           struct.unpack_from("<d", raw, 0)[0],
                           struct.unpack_from("<d", raw, 8)[0],
                           struct.unpack_from("<d", raw, 16)[0],
                           struct.unpack_from("<I", raw, 0x20)[0])


def _start(folder: Path):
    before = json.loads((folder/"before.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    observations = json.loads((folder/"observation.json").read_text(encoding="utf-8"))["phases"]
    phases = {name: _phase(folder, name, before, manifest, obs)[1]
              for name, obs in zip(("step_entry", "force_entry", "post_bulk", "force_exit"), observations)}
    if (before["source_sha256"] != manifest["source_sha256"] or
            manifest["tgm_sha256"] != PROBE_SHA or len(phases) != 4):
        raise ValueError("Start capture provenance")
    return before, manifest, phases


def _target(folder: Path):
    before = json.loads((folder/"before.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    observation = validate_512(folder, before)
    saved = json.loads((folder/"observation.json").read_text(encoding="utf-8"))
    if (saved != observation or manifest["source_sha256"] != before["source_sha256"] or
            manifest["tgm_sha256"] != before["tgm_sha256"] or manifest["step"] != 512):
        raise ValueError("Target capture provenance")
    raw = (folder/"pre.bin").read_bytes()
    return before, manifest, raw[:0x2a0], raw[0x2a0:]


def compare(start_dir: Path, target_dir: Path, tgm: Path, *, max_steps: int = 513,
            deadline_seconds: float = 120., bulk_helper: Path | None = None,
            parity_report: Path | None = None, resume_from: Path | None = None,
            checkpoint_out: Path | None = None, checkpoint_at: int | None = None) -> dict:
    if not 1 <= max_steps <= 513 or not 1 <= deadline_seconds <= 7200:
        raise ValueError("Bounded step/time limits required")
    if (checkpoint_at is None) != (checkpoint_out is None):
        raise ValueError("Checkpoint directory and counter must be supplied together")
    if checkpoint_at is not None and not 0 <= checkpoint_at < max_steps:
        raise ValueError("Checkpoint counter outside selected replay")
    if checkpoint_out is not None and Path(checkpoint_out).exists():
        raise ValueError("Fresh checkpoint directory required")
    started = monotonic()
    start_before, start_manifest, phases = _start(start_dir)
    target_before, target_manifest, target_header, target_states = _target(target_dir)
    if (start_before["pid"] == target_before["pid"] or
            start_manifest["source_sha256"] != target_manifest["source_sha256"] or
            start_manifest["tgm_sha256"] != target_manifest["tgm_sha256"] or
            digest(tgm.read_bytes()) != PROBE_SHA):
        raise ValueError("Distinct native runs with identical executable/TGM required")
    bulk_kernel = None
    if bulk_helper is not None:
        if parity_report is None:
            raise ValueError("Sport225 full-step parity report required for DLL")
        from tyres.reconstruction.native_bulk import NativeHexForce
        bulk_kernel = NativeHexForce(bulk_helper)
        proof = json.loads(parity_report.read_text(encoding="utf-8"))
        cases = proof.get("cases", [])
        if (proof.get("all_exact") is not True or len(cases) != 2 or
                [c.get("case") for c in cases] !=
                ["case5_start_counter0", "native_seed_counter512"] or
                not all(c.get("full_step_bitwise_exact") is True and
                        c.get("refresh_rotations") is True for c in cases) or
                proof.get("dll_sha256") != bulk_kernel.build_report["output_sha256"] or
                proof.get("source_sha256") != bulk_kernel.build_report["source_sha256"] or
                proof.get("tgm_sha256") != PROBE_SHA):
            raise ValueError("Sport225 DLL parity proof differs")
    start_header = phases["step_entry"]["qsa_header"]
    controls = _controls(start_header, start_before)
    target_controls = _controls(target_header, target_before)
    stable = ("carcass_temperature_k", "plane_normal", "plane_offset",
              "outer_pressure_pa", "gas", "tension_fraction", "compression_fraction",
              "transition_blend", "angular_speed_rad_s", "selected_force",
              "selected_torque", "patch_force", "width_parameter", "step_factor",
              "time_scale_s", "goal_load_n")
    if any(controls[k] != target_controls[k] for k in stable):
        raise ValueError("Cross-run case-5 controls differ")
    controls["step_counter"] = 0xffffffff
    prepared = prepare_source_state(load_tgm(tgm).require_valid(), controls)
    state = replace(prepared.state, forces=((0., 0., 0.),)*COUNT)
    native_start = phases["step_entry"]["states"]
    start_check = {"positions": _equal(state.positions, _vectors(native_start, 0x30)),
                   "velocities": _equal(state.velocities, _vectors(native_start, 0x18)),
                   "forces": _equal(state.forces, _vectors(native_start, 0))}
    if any(value["exact"] != value["components"] for value in start_check.values()):
        raise ValueError("Native/TGM case-5 start state differs")
    history = _globals(phases["step_entry"]["scheduler_globals"])
    total_mass = native_total_mass(state.masses)
    control_sha = digest(json.dumps(controls, sort_keys=True, separators=(",", ":"),
                                    allow_nan=False).encode("utf-8"))
    provenance = {
        "source_exe_sha256": start_manifest["source_sha256"],
        "tgm_sha256": PROBE_SHA,
        "start_manifest_sha256": digest((Path(start_dir)/"manifest.json").read_bytes()),
        "target_manifest_sha256": digest((Path(target_dir)/"manifest.json").read_bytes()),
        "controls_sha256": control_sha,
        "replay_source_sha256": source_digest(ROOT),
        "bulk_dll_sha256": None if bulk_kernel is None else bulk_kernel.build_report["output_sha256"],
        "bulk_parity_sha256": None if parity_report is None else digest(parity_report.read_bytes()),
    }
    preparation_seconds = monotonic() - started
    integration_started = monotonic()
    first_force = None
    checkpoints = []
    last_counter = -1
    start_counter = 0
    resumed = None
    if resume_from is not None:
        state, history, diagnostics, metadata = load_checkpoint(
            resume_from, state, expected_provenance=provenance)
        start_counter = state.step_counter + 1
        if start_counter >= max_steps:
            raise ValueError("Resume checkpoint is beyond selected last step")
        if checkpoint_at is not None and checkpoint_at < start_counter:
            raise ValueError("Checkpoint counter precedes resumed step")
        first_force = diagnostics.get("first_force")
        checkpoints = diagnostics["checkpoints"]
        last_counter = state.step_counter
        resumed = {"directory": str(Path(resume_from)),
                   "last_counter": metadata["last_counter"],
                   "payload_sha256": metadata["payload_sha256"]}
    saved = None
    stopped = "step_limit"
    for counter in range(start_counter, max_steps):
        if counter > start_counter and monotonic()-started >= deadline_seconds:
            stopped = "wall_time_limit"
            break
        prior = state
        inputs = prepared.assembly_inputs if bulk_kernel is None else {
            **prepared.assembly_inputs, "bulk_force_kernel": bulk_kernel}
        result = nonaxisymmetric_step(state, assembly_inputs=inputs,
                                     gas=prepared.gas, step_factor=controls["step_factor"],
                                     time_scale=controls["time_scale_s"], auto_damping=True,
                                     goal_load=controls["goal_load_n"], capture_stages=False)
        state = result.state
        if counter == 0:
            first_force = _equal(state.forces, _vectors(phases["force_exit"]["states"], 0))
        if counter == 512:
            checkpoints.append({"counter": counter,
                                "positions": _equal(state.positions, _vectors(target_states, 0x30)),
                                "velocities": _equal(state.velocities, _vectors(target_states, 0x18)),
                                "previous_forces": _equal(prior.forces, _vectors(target_states, 0x98)),
                                "ramp": [state.ramp, target_controls["ramp"]],
                                "damping": [state.damping, target_controls["damping"]]})
        metric = completion_metric(state.forces, total_mass=total_mass,
                                   full_state_count=COUNT, section_count=122,
                                   axisymmetric=False)
        adaptive = adaptive_update(history, mean_force=metric.mean_force_norm,
                                   ramp=state.ramp, user_dt_multiplier=controls["step_factor"],
                                   round_to_int=round)
        history = adaptive.history
        state = replace(state, ramp=adaptive.ramp)
        if counter in (0, 3, 31, 32) or counter % 32 == 31:
            checkpoints.append({"counter": counter, "global_counter": history.counter,
                                "mean_force_norm": metric.mean_force_norm,
                                "sampled": adaptive.sampled, "ramp": state.ramp,
                                "damping": state.damping,
                                "elapsed_seconds": monotonic()-started})
        last_counter = counter
        if counter == checkpoint_at:
            metadata = save_checkpoint(checkpoint_out, state, history,
                                       provenance=provenance,
                                       diagnostics={"first_force": first_force,
                                                    "checkpoints": checkpoints})
            saved = {"directory": str(Path(checkpoint_out)),
                     "last_counter": counter,
                     "payload_sha256": metadata["payload_sha256"]}
    return {"provenance": {"start_pid": start_before["pid"],
                           "target_pid": target_before["pid"],
                           "source_sha256": start_manifest["source_sha256"],
                           "tgm_sha256": PROBE_SHA,
                           "cross_run": True,
                           "same_integration_epoch": False},
            "start": start_check, "first_force": first_force,
            "target_counter": 512, "last_replayed_counter": last_counter,
            "stop_reason": stopped, "deadline_seconds": deadline_seconds,
            "elapsed_seconds": monotonic()-started,
            "preparation_seconds": preparation_seconds,
            "integration_seconds": monotonic()-integration_started,
            "bulk_kernel": None if bulk_kernel is None else {
                "dll_sha256": bulk_kernel.build_report["output_sha256"],
                "source_sha256": bulk_kernel.build_report["source_sha256"],
                "parity_report_sha256": digest(parity_report.read_bytes())},
            "resumed": resumed, "checkpoint_saved": saved,
            "checkpoints": checkpoints,
            "limit": "Cross-run diagnostic only; no native integration-exit oracle or matched scheduler epoch"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start_capture", type=Path)
    parser.add_argument("target_capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-steps", type=int, default=513)
    parser.add_argument("--deadline-seconds", type=float, default=120.)
    parser.add_argument("--bulk-helper", type=Path)
    parser.add_argument("--parity-report", type=Path)
    parser.add_argument("--resume-from", type=Path)
    parser.add_argument("--checkpoint-out", type=Path)
    parser.add_argument("--checkpoint-at", type=int)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.start_capture, args.target_capture, args.tgm,
                     max_steps=args.max_steps, deadline_seconds=args.deadline_seconds,
                     bulk_helper=args.bulk_helper, parity_report=args.parity_report,
                     resume_from=args.resume_from, checkpoint_out=args.checkpoint_out,
                     checkpoint_at=args.checkpoint_at)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("provenance", "first_force",
                                          "last_replayed_counter", "stop_reason",
                                          "elapsed_seconds")}, indent=2))


if __name__ == "__main__":
    main()
