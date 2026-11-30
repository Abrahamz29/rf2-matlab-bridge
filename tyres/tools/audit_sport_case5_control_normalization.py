"""Replay Sport225 Case 5 with the retained native run's two differing controls.

Bounded sensitivity audit: source checkpoint 32, native plane offset, and the
native global-counter epoch. This does not identify the first native operation
that differs, because native packets for steps 98–111 were not retained.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from compare_sport_case5_start_to512 import _start
from compare_sport_step512_to538 import _controls
from compare_rf2_sport_case5_111 import _kernel, _vector_comparison, STATE_COUNT, VECTOR_FIELDS
from compare_rf2_sport_case5_127 import _native_capture
from qsa_replay_checkpoint import load as load_checkpoint, source_digest
from tyres.reconstruction.qsa_automated import adaptive_update
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.qsa_step import nonaxisymmetric_step
from tyres.reconstruction.tgm_input import load_tgm


def audit(native_dir: Path, checkpoint: Path, start_dir: Path, anchor_dir: Path,
          tgm: Path, dll: Path, parity_report: Path) -> dict:
    native_dir, checkpoint, start_dir, anchor_dir, tgm = map(
        Path, (native_dir, checkpoint, start_dir, anchor_dir, tgm))
    before, start_manifest, phases = _start(start_dir)
    native_before, native_manifest, native_manifest_sha = _native_capture(native_dir, tgm)
    if (start_manifest["source_sha256"] != native_manifest["source_sha256"] or
            start_manifest["tgm_sha256"] != native_manifest["tgm_sha256"] or
            hashlib.sha256(tgm.read_bytes()).hexdigest() != native_manifest["tgm_sha256"] or
            before["pid"] == native_before["pid"]):
        raise ValueError("Different native run or fixture identity")
    controls = _controls(phases["step_entry"]["qsa_header"], before)
    native97 = (native_dir / "counter97_scheduled.bin").read_bytes()
    native_controls = _controls(native97[:0x2a0], native_before)
    stable = ("carcass_temperature_k", "plane_normal", "outer_pressure_pa",
              "gas", "tension_fraction", "compression_fraction",
              "transition_blend", "angular_speed_rad_s", "selected_force",
              "selected_torque", "patch_force", "width_parameter",
              "step_factor", "time_scale_s", "goal_load_n")
    if any(controls[key] != native_controls[key] for key in stable):
        raise ValueError("Other native controls differ")
    controls["step_counter"] = 0xffffffff
    prepared = prepare_source_state(load_tgm(tgm).require_valid(), controls)
    template = replace(prepared.state, forces=((0., 0., 0.),) * STATE_COUNT)
    kernel = _kernel(Path(dll), Path(parity_report))
    provenance = {
        "source_exe_sha256": start_manifest["source_sha256"],
        "tgm_sha256": start_manifest["tgm_sha256"],
        "start_manifest_sha256": hashlib.sha256((start_dir / "manifest.json").read_bytes()).hexdigest(),
        "target_manifest_sha256": hashlib.sha256((anchor_dir / "manifest.json").read_bytes()).hexdigest(),
        "controls_sha256": hashlib.sha256(json.dumps(controls, sort_keys=True,
            separators=(",", ":"), allow_nan=False).encode()).hexdigest(),
        "replay_source_sha256": source_digest(ROOT),
        "bulk_dll_sha256": kernel.build_report["output_sha256"],
        "bulk_parity_sha256": hashlib.sha256(Path(parity_report).read_bytes()).hexdigest(),
    }
    state, history, _, saved = load_checkpoint(checkpoint, template,
                                               expected_provenance=provenance)
    if state.step_counter != 32:
        raise ValueError("Expected source step 32")
    source_epoch = history.counter
    native_epoch97 = struct.unpack_from("<I", native97, 0x2b8)[0]
    delta = native_epoch97 - (source_epoch + (97 - 32))
    if delta != -1000 or delta % 4:
        raise ValueError("Unexpected scheduler epoch difference")
    original_offset = state.plane_offset
    state = replace(state, plane_offset=native_controls["plane_offset"])
    history = replace(history, counter=(history.counter + delta) & 0xffffffff)
    observations = []
    minimum_clearance = float("inf")
    first_contact_step = None
    width_changed = False
    patch_force_changed = False
    sampled = []
    inputs = {**prepared.assembly_inputs, "bulk_force_kernel": kernel}
    total_mass = native_total_mass(state.masses)
    for counter in range(33, 113):
        result = nonaxisymmetric_step(
            state, assembly_inputs=inputs, gas=prepared.gas,
            step_factor=controls["step_factor"], time_scale=controls["time_scale_s"],
            auto_damping=True, goal_load=controls["goal_load_n"],
            capture_stages=False)
        state = result.state
        clearance = min(row[1] - state.plane_offset for row in state.positions)
        minimum_clearance = min(minimum_clearance, clearance)
        if clearance <= 0 and first_contact_step is None:
            first_contact_step = counter
        width_changed |= state.width_parameter != -1.0
        patch_force_changed |= state.patch_force != (0.0, 0.0)
        metric = completion_metric(state.forces, total_mass=total_mass,
                                   full_state_count=STATE_COUNT, section_count=122,
                                   axisymmetric=False)
        update = adaptive_update(history, mean_force=metric.mean_force_norm,
                                 ramp=state.ramp,
                                 user_dt_multiplier=controls["step_factor"],
                                 round_to_int=round)
        history = update.history
        state = replace(state, ramp=update.ramp)
        if update.sampled:
            sampled.append(counter)
        if counter in (97, 112):
            raw = (native_dir / f"counter{counter}_scheduled.bin").read_bytes()
            observations.append({
                "step": counter,
                "clearance_m": clearance,
                "global_counter": history.counter,
                "native_global_counter": struct.unpack_from("<I", raw, 0x2b8)[0],
                "plane_offset": state.plane_offset,
                "native_plane_offset": struct.unpack_from("<d", raw, 0x88)[0],
                "vectors": {name: _vector_comparison(getattr(state, {
                    "position": "positions", "velocity": "velocities",
                    "current_force": "forces"}[name]), raw, offset)
                    for name, offset in VECTOR_FIELDS.items()
                    if name != "previous_force"},
            })
    return {
        "source_checkpoint_payload_sha256": saved["payload_sha256"],
        "source_digest": provenance["replay_source_sha256"],
        "native_manifest_sha256": native_manifest_sha,
        "original_offset": original_offset,
        "native_offset": native_controls["plane_offset"],
        "global_counter_delta": delta,
        "minimum_source_clearance_steps33_112_m": minimum_clearance,
        "first_source_contact_step": first_contact_step,
        "width_changed": width_changed,
        "patch_force_changed": patch_force_changed,
        "sampled_steps": sampled,
        "observations": observations,
        "scope": "Sensitivity replay from source step32 with native run's offset/counter epoch; native intermediate steps unavailable",
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("native_dir", "checkpoint", "start_dir", "anchor_dir",
                 "tgm", "dll", "parity_report"):
        p.add_argument(name, type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        p.error("Fresh output path required")
    result = audit(a.native_dir, a.checkpoint, a.start_dir, a.anchor_dir,
                   a.tgm, a.dll, a.parity_report)
    a.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"minimum_clearance_m": result["minimum_source_clearance_steps33_112_m"],
                      "observations": result["observations"]}, indent=2))


if __name__ == "__main__":
    main()
