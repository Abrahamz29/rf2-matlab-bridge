"""Capture one completed native matrix point for the exact one-point R1 probe.

The existing R1-specific idle snapshot and generic matrix packet decoder are
reused. This script never starts tTool; it arms a one-shot read-only hook after
validating a virgin probe source and process.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

from build_qsa_matrix_probe import SOURCE_SHA as ORIGINAL_TGM_SHA, derive as derive_prefix
from build_qsa_onepoint_lookup import derive as derive_matching_lookup
from capture_rf2_qsa_matrix import (
    SOURCE_SHA, decode_packet, digest, save_json,
)
from capture_rf2_qsa_snapshot import capture


ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = ROOT / "tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm"
PROBE_SHA = "5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f"
STATE_COUNT = 69 * 2 * 210


def validate_probe(tgm: Path) -> None:
    source = ORIGINAL.read_bytes()
    if digest(source) != ORIGINAL_TGM_SHA:
        raise ValueError("Original R1 source differs")
    prefix, prefix_report = derive_prefix(source)
    expected, report = derive_matching_lookup(source, prefix)
    if (prefix_report["derived_sha256"] != report["onepoint_prefix_sha256"] or
            report["derived_sha256"] != PROBE_SHA or tgm.read_bytes() != expected):
        raise ValueError("Exact one-point diagnostic TGM with matching lookup required")


def validate_idle(before: dict, pid: int) -> None:
    if (before.get("pid") != pid or before.get("source_sha256") != SOURCE_SHA or
            before.get("tgm_sha256") != PROBE_SHA or
            (before.get("nodes"), before.get("layers"), before.get("sections")) != (69, 2, 210)):
        raise ValueError("Probe process/source/geometry identity")
    if before.get("step_counter") != 0xffffffff or any(before["ui_flags"].values()):
        raise ValueError("Require idle virgin QSA")
    scheduler = before["automatic_scheduler"]
    if (not scheduler["adaptive_history_stable"] or
            scheduler["before"]["adaptive_history"]["counter"] != 0):
        raise ValueError("Require zero stable adaptive history")
    states = before["states"]
    if len(states) != STATE_COUNT or any(
            any(value != 0.0 for value in (*state["force"], *state["velocity"],
                                            *state["previous_force"])) for state in states):
        raise ValueError("Require virgin state force and velocity")


def config(before: dict) -> dict:
    if len(before["profile"]) != 69:
        raise ValueError("Profile count")
    return {"base": before["loaded_image_base"], "qsa": before["qsa"],
            "controller": before["controller"], "nodes": 69, "layers": 2,
            "sections": 210, "structural_test_limit": 5,
            "expected_axes": [210000.0, 348.15, 0.0],
            "outer_profile": [item["outer"] for item in before["profile"]]}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError("Fresh output and bounded timeout required")
    validate_probe(tgm)
    before = capture(pid, tgm)
    validate_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != SOURCE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    script = (Path(__file__).with_name("capture_rf2_qsa_matrix.js")
              .read_text(encoding="utf-8").replace("const cfg=CONFIG",
              "const cfg=" + json.dumps(config(before)), 1))
    if "const cfg=CONFIG" in script:
        raise ValueError("Matrix hook config injection failed")
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_qsa_matrix_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    meta = json.loads((out / "matrix-ranges.json").read_text(encoding="utf-8"))
    observation = decode_packet(meta, (out / "matrix.bin").read_bytes(), before)
    if (observation["test_id"] != 4 or observation["axis_counts"] != [1, 1, 1] or
            (observation["pressure_pa"], observation["temperature_k"],
             observation["angular_speed_rad_s"]) != (210000.0, 348.15, 0.0)):
        raise ValueError("Expected one-point completed My matrix and source axes")
    if digest(source.read_bytes()) != SOURCE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source changed during capture")
    save_json(out / "observation.json", observation)
    save_json(out / "manifest.json", {"source_sha256": SOURCE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "observation": observation,
              "limitations": ["Native tTool acceptance and convergence required",
                              "One diagnostic operating point only",
                              "Matrix inversion alone does not validate prior equilibria"]})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=7200)
    args = parser.parse_args()
    print(capture_probe(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
