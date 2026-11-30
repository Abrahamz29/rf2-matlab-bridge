"""Diagnose the first R1 Fy anchor residual with captured native angle pairs.

This is a source/profile-gated boundary audit. It compares host math and
captured native trigonometry inside the same post-bulk force replay, regardless
of the current QSA production trigonometric implementation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

import audit_fy_first_after_bulk as downstream
from capture_rf2_fy_anchor_angles import validate_trace
from compare_native_fy_trajectory import read_phase


def load_angles(folder: Path) -> tuple[list[tuple[float, float]], dict]:
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    raw = (folder / "trace.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["trace_sha256"]:
        raise ValueError("Native angle trace digest changed")
    if (manifest["source_sha256"] != before["source_sha256"] or
            manifest["tgm_sha256"] != before["tgm_sha256"]):
        raise ValueError("Native angle source identity changed")
    report = validate_trace(json.loads(raw), before)
    observation = json.loads((folder / "observation.json").read_text(encoding="utf-8"))
    if json.loads(json.dumps(report)) != observation:
        raise ValueError("Angle observation differs from raw trace")
    candidates = [item for item in report["candidate_210_pairs"] if item["site"] == 0]
    if len(candidates) != 1:
        raise ValueError("Exactly one full anchor callsite-0 angle sequence required")
    angles = [(struct.unpack("<d", bytes.fromhex(pair["sin_le64"]))[0],
               struct.unpack("<d", bytes.fromhex(pair["cos_le64"]))[0])
              for pair in candidates[0]["pairs"]]
    if len(angles) != 210:
        raise ValueError("Expected 210 native section angles")
    return angles, {"manifest": manifest, "before": before, "trace_sha256": manifest["trace_sha256"]}


def _binary_equal(a: float, b: float) -> bool:
    return struct.pack("<d", a) == struct.pack("<d", b)


def first_step_integration(force, virgin_folder: Path, identity: dict) -> dict:
    virgin_folder = Path(virgin_folder)
    virgin_manifest = json.loads((virgin_folder / "manifest.json").read_text(encoding="utf-8"))
    for key in ("source_sha256", "tgm_sha256"):
        if virgin_manifest[key] != identity[key]:
            raise ValueError(f"Virgin/angle {key} mismatch")
    _, header, start, history, _ = read_phase(virgin_folder, "start")
    _, _, after, _, _ = read_phase(virgin_folder, "after1")
    if len(start) != len(after) or len(start) != len(force):
        raise ValueError("First-step state dimensions differ")
    dt = (struct.unpack_from("<d", header, 0x10)[0] *
          struct.unpack_from("<d", header, 0x8)[0]) * min(
              struct.unpack_from("<d", header, 0x18)[0] + 0.0002, 1.0)
    damping = struct.unpack_from("<d", header, 0x28)[0]
    counts = {"force": 0, "velocity": 0, "position": 0}
    for index, (initial, previous, final, corrected) in enumerate(zip(start, history, after, force)):
        if any(x != 0.0 for x in (*initial[:6], *previous)):
            raise ValueError(f"Nonzero virgin initial force/history/velocity at {index}")
        factor = (1.0 / initial[9]) * dt
        for axis in range(3):
            assembled = corrected[axis]
            velocity = damping * initial[axis + 3] + (assembled + (assembled - initial[axis]) * 0.1) * factor
            position = dt * velocity + initial[axis + 6]
            counts["force"] += _binary_equal(assembled, final[axis])
            counts["velocity"] += _binary_equal(velocity, final[axis + 3])
            counts["position"] += _binary_equal(position, final[axis + 6])
    return {"dt_s": dt, "components": len(force) * 3,
            "exact_binary64_components": counts}


def replay(stage_folder: Path, angle_folder: Path, virgin_folder: Path | None = None) -> dict:
    angles, identity = load_angles(angle_folder)
    stage_folder = Path(stage_folder)
    stage_before = json.loads((stage_folder / "before.json").read_text(encoding="utf-8"))
    for key in ("source_sha256", "tgm_sha256"):
        if stage_before[key] != identity["before"][key]:
            raise ValueError(f"Stage/angle {key} mismatch")
    if (stage_before["nodes"], stage_before["layers"], stage_before["sections"]) != (69, 2, 210):
        raise ValueError("Unexpected stage geometry")
    if [item["outer"] for item in stage_before["profile"]] != [item["outer"] for item in identity["before"]["profile"]]:
        raise ValueError("Stage/angle profile mismatch")

    original = downstream.anchor_force

    def captured_anchor(position, inner_geometry, outer_geometry, *, layer_index,
                        layer_count, section_index, section_count, stiffness,
                        initial_force=(0.0, 0.0, 0.0)):
        if section_count != 210 or not 0 <= section_index < 210:
            raise ValueError("Native angle table only covers 210 R1 sections")
        sine, cosine = angles[section_index]
        fraction = 0.0 if layer_count == 1 else layer_index / (layer_count - 1)
        x = (outer_geometry[0] - inner_geometry[0]) * fraction + inner_geometry[0]
        radial = (outer_geometry[1] - inner_geometry[1]) * fraction + inner_geometry[1]
        target = (x, radial * cosine, radial * sine)
        return ((target[0] - position[0]) * stiffness + initial_force[0],
                stiffness * (target[1] - position[1]) + initial_force[1],
                stiffness * (target[2] - position[2]) + initial_force[2])

    corrected_force = []
    original_difference = downstream.vector_difference

    def record_final_force(predicted, actual):
        corrected_force.extend(predicted)
        return original_difference(predicted, actual)

    native_angles = angles
    host_angles = [(math.sin((section * math.tau) / 210),
                    math.cos((section * math.tau) / 210)) for section in range(210)]
    downstream.anchor_force = captured_anchor
    try:
        angles = host_angles
        baseline = downstream.audit(stage_folder)
        angles = native_angles
        downstream.vector_difference = record_final_force
        substituted = downstream.audit(stage_folder)
    finally:
        downstream.anchor_force = original
        downstream.vector_difference = original_difference
    if len(corrected_force) != 28980:
        raise ValueError("Captured force replay did not emit all nodes")
    result = {
        "source_sha256": identity["manifest"]["source_sha256"],
        "tgm_sha256": identity["manifest"]["tgm_sha256"],
        "angle_trace_sha256": identity["trace_sha256"],
        "baseline": baseline["same_entry_after_bulk_final_error"],
        "captured_angles": substituted["same_entry_after_bulk_final_error"],
        "baseline_anchor_exact": baseline["anchor_exact_components"],
        "captured_anchor_exact": substituted["anchor_exact_components"],
        "native_angle_sectors": [25, 30, 83, 95, 140, 175],
        "limitations": [
            "Native sine/cosine values are captured inputs, not a source-independent implementation.",
            "Only one first-Fy-step downstream force boundary is checked.",
        ],
    }
    if virgin_folder is not None:
        result["first_step_integration"] = first_step_integration(
            corrected_force, virgin_folder, identity["manifest"])
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage_capture", type=Path)
    parser.add_argument("angle_capture", type=Path)
    parser.add_argument("--virgin", type=Path,
                        help="Optional independent virgin start/after1 packets for first-step integration")
    args = parser.parse_args()
    print(json.dumps(replay(args.stage_capture, args.angle_capture, args.virgin), indent=2))


if __name__ == "__main__":
    main()
