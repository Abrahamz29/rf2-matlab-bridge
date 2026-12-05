"""Validate an already captured, linked Sport225 Case-3/4 native packet set."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, digest, save_json
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record
from capture_rf2_sport_case0_force_phases import PROLOGUES
from capture_rf2_sport_case3_boundary_success import validate_capture


def validate_existing(out: Path, tgm: Path) -> dict:
    before = json.loads((out / "before.json").read_text())
    if digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Pinned one-point TGM changed")
    if digest(Path(before["source"]).read_bytes()) != EXE_SHA:
        raise ValueError("Pinned ModMode executable changed")
    compact = probe_record(tgm)
    template = Path(__file__).with_name(
        "capture_rf2_sport_case3_boundary_success.js").read_text(encoding="utf-8")
    if (template.count("const cfg=CONFIG") != 1 or
            template.count("Interceptor.attach(base.add(0x99f260)") != 1 or
            template.count("Interceptor.attach(base.add(0x9a3cd0)") != 1):
        raise ValueError("Native recorder template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": 2, "sections": 122,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "axis_force_prologue": PROLOGUES["axis_force"],
           "max_getters": 800}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    observation = validate_capture(out, before)
    obs_path = out / "observation.json"
    if obs_path.exists():
        if json.loads(obs_path.read_text()) != observation:
            raise ValueError("Existing observation differs from validated packets")
    else:
        save_json(obs_path, observation)
    manifest = {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "case2_matrix_sha256": observation["firststep"]["case2_matrix_sha256"],
              "case3_matrix_sha256": observation["case3_matrix_sha256"],
              "case3_phase_sha256": {row["kind"]: row["packet_sha256"]
                                     for row in observation["firststep"]["case3_phases"]},
              "milestone_sha256": {row["kind"]: row["packet_sha256"]
                                   for row in observation["milestones"]}}
    manifest_path = out / "manifest.json"
    if manifest_path.exists():
        if json.loads(manifest_path.read_text()) != manifest:
            raise ValueError("Existing manifest differs from validated packets")
    else:
        save_json(manifest_path, manifest)
    return observation


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--tgm", type=Path, default=Path(
        "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"))
    args = parser.parse_args()
    observation = validate_existing(args.out, args.tgm)
    print(json.dumps({"steps": observation["case3_completed_steps"],
                      "convergence": observation["computed_convergence"],
                      "first_display_getters": len(observation["first_display_getters"]),
                      "case4_setup_getters": len(observation["case4_setup_getters"])},
                     indent=2))


if __name__ == "__main__":
    main()
