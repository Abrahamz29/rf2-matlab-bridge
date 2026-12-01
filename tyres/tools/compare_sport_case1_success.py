"""Compare phase-identified native Sport225 Case-1 success to source step 48000."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]
from capture_rf2_sport_case1_success import (BASE_BYTES, CONTROLLER_BYTES,
    PROFILE_BYTES, STATE_COUNT, validate_capture)
from compare_sport_case1_earlysteps import compare_vector

OUT = ROOT / "tyres/output/reconstruction"
NATIVE = OUT / "sport225-case1-success-display22-20261201-run1"
SOURCE = OUT / "sport225-case1-counter22-to-success-20261201/segment-11-target-48000.json"
OLD = OUT / "sport225-case0-firststeps-combined-20261130-pid46568"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scalar_rows(raw: bytes, source: list[float], offset: int) -> dict:
    if len(source) != STATE_COUNT:
        raise ValueError("Source scalar count")
    equal = 0
    maximum = 0.
    first = None
    for i, expected in enumerate(source):
        if not math.isfinite(expected):
            raise ValueError("Nonfinite source scalar")
        at = 0x2d0 + i * 0xb0 + offset
        native = struct.unpack_from("<d", raw, at)[0]
        if raw[at:at+8] == struct.pack("<d", expected):
            equal += 1
        else:
            maximum = max(maximum, abs(native - expected))
            if first is None:
                first = {"index": i, "native": native, "source": expected}
    return {"bitwise_equal_rows": equal, "changed_rows": STATE_COUNT-equal,
            "max_abs_difference": maximum, "first_difference": first}


def compare(native_dir: Path, source_path: Path, old_dir: Path) -> dict:
    before = json.loads((native_dir / "before.json").read_text(encoding="utf-8"))
    observation = validate_capture(native_dir, before)
    manifest = json.loads((native_dir / "manifest.json").read_text(encoding="utf-8"))
    report = json.loads(source_path.read_text(encoding="utf-8"))
    checkpoint = source_path.with_suffix(".checkpoint")
    source_manifest = json.loads((checkpoint / "manifest.json").read_text(encoding="utf-8"))
    if (sha(checkpoint / "manifest.json") != report["checkpoint_manifest_sha256"] or
            sha(checkpoint / "state.json.gz") != source_manifest["state_sha256"] or
            sha(checkpoint / "control.json") != source_manifest["control_sha256"]):
        raise ValueError("Source checkpoint hashes")
    with gzip.open(checkpoint / "state.json.gz", "rt", encoding="utf-8") as handle:
        source = json.load(handle)
    control = json.loads((checkpoint / "control.json").read_text(encoding="utf-8"))
    if (report["steps"] != control["steps"] != source["iteration"] or
            source["step_counter"] != 47999 or control["display_counter"] != 69 or
            report["global_scheduler_counter"] != 68000):
        raise ValueError("Source final step/scheduler/display")
    old_meta = json.loads((old_dir / "early-1-ranges.json").read_text(encoding="utf-8"))
    old_before = json.loads((old_dir / "before.json").read_text(encoding="utf-8"))
    if (len({manifest["source_sha256"], before["source_sha256"],
             source_manifest["provenance"]["executable"]}) != 1 or
            len({manifest["tgm_sha256"], before["tgm_sha256"],
                 source_manifest["provenance"]["tgm"]}) != 1):
        raise ValueError("Source/native binary identity")
    if (report["identity"]["executable_sha256"] != before["source_sha256"] or
            report["identity"]["tgm_sha256"] != before["tgm_sha256"] or
            old_before["source_sha256"] != before["source_sha256"] or
            old_before["tgm_sha256"] != before["tgm_sha256"]):
        raise ValueError("Native/source/old profile provenance")
    if (observation["case0_completed_steps"] != 20000 or
            observation["case0_display_counter"] != 20 or
            observation["case1_entry_display_counter"] != 22 or
            observation["case1_completed_steps"] != 48000 or
            observation["case1_success_display_counter"] != 69 or
            control["display_counter"] != 69):
        raise ValueError("Phase/branch identity")
    meta = json.loads((native_dir / "case1_success.json").read_text(encoding="utf-8"))
    raw = (native_dir / "case1_success.bin").read_bytes()
    if sha(native_dir / "case1_success.bin") != manifest["case1_success_sha256"]:
        raise ValueError("Native success packet hash")
    base = raw[:BASE_BYTES]
    vectors = {name: compare_vector(base, source[key], offset) for name, key, offset in (
        ("stored_force", "forces", 0), ("velocity", "velocities", 0x18),
        ("position", "positions", 0x30))}
    scalars = {"mass": scalar_rows(base, source["masses"], 0x48),
               "plane_contact": scalar_rows(base, control["contact"], 0x90)}
    header = raw[:0x2a0]
    native_scheduler = meta["scheduler"]
    source_scheduler = control["adaptive_history"]
    scheduler = {"counter": {"native": native_scheduler["counter"],
                             "source": source_scheduler["counter"]},
                 "stagnant_samples": {"native": native_scheduler["stagnant"],
                                      "source": source_scheduler["stagnant_samples"]}}
    for key in ("previous_mean", "previous_previous_mean", "reference_mean"):
        scheduler[key] = {"native": native_scheduler[key],
                          "source": source_scheduler[key],
                          "difference": native_scheduler[key] - source_scheduler[key]}
    old_raw = (old_dir / "early-1.bin").read_bytes()
    profile_range = next(r for r in old_meta["ranges"] if r["label"] == "profile")
    old_state_range = next(r for r in old_meta["ranges"] if r["label"] == "states")
    old_scheduler_range = next(r for r in old_meta["ranges"] if r["label"] == "scheduler_globals")
    old_states = old_raw[old_state_range["offset"]:old_state_range["offset"]+old_state_range["size"]]
    old_scheduler = old_raw[old_scheduler_range["offset"]:old_scheduler_range["offset"]+old_scheduler_range["size"]]
    if len(old_states) != STATE_COUNT * 0xb0 or len(old_scheduler) != 40:
        raise ValueError("Old native state/scheduler packet layout")
    old_profile = old_raw[profile_range["offset"]:profile_range["offset"]+profile_range["size"]]
    profile = raw[BASE_BYTES:BASE_BYTES+PROFILE_BYTES]
    controller = raw[BASE_BYTES+PROFILE_BYTES:]
    return {"schema": 1, "kind": "sport225_case1_success_source_comparison",
            "native_manifest_sha256": sha(native_dir / "manifest.json"),
            "native_packet_sha256": sha(native_dir / "case1_success.bin"),
            "source_checkpoint_manifest_sha256": sha(source_path.with_suffix(".checkpoint") / "manifest.json"),
            "phase": {"case0_steps": 20000, "case0_display": 20,
                      "case1_entry_display": 22, "case1_steps": 48000,
                      "case1_success_display": 69, "getter_calls": observation["getter_count"]},
            "vectors": vectors, "scalars": scalars,
            "ramp": {"native": struct.unpack_from("<d", header, 0x18)[0],
                      "source": source["ramp"]},
            "damping": {"native": struct.unpack_from("<d", header, 0x28)[0],
                         "source": source["damping"]},
            "scheduler": scheduler,
            "residual": {"native_n": observation["computed_convergence"]["error_n"],
                         "source_n": report["latest"]["combined_error"],
                         "difference_n": observation["computed_convergence"]["error_n"] -
                                         report["latest"]["combined_error"],
                         "native_complete": observation["computed_convergence"]["complete"],
                         "source_complete": report["latest"]["complete"]},
            "profile": {"native_success_sha256": hashlib.sha256(profile).hexdigest(),
                        "old_native_success_sha256": hashlib.sha256(old_profile).hexdigest(),
                        "matches_old_native_success": profile == old_profile,
                        "size": len(profile),
                        "limit": "Source checkpoint does not serialize the native 0x2d0-byte profile records."},
            "old_native_final": {"state_bytes_bitwise_equal_to_phase_identified_native":
                                 old_states == raw[0x2d0:BASE_BYTES],
                                 "scheduler_bytes_bitwise_equal_to_phase_identified_native":
                                 old_scheduler == raw[0x2a0:0x2a0+40],
                                 "state_bytes": len(old_states),
                                 "limit": "Old recorder lacks display and getter metadata; equality is an end-state observation, not proof of its entry phase."},
            "controller": {"size": len(controller),
                           "display_counter": struct.unpack_from("<I", controller, 0x169c)[0],
                           "running_flag": controller[0x23a4],
                           "qsa_object_address": int(before["qsa"], 16),
                           "qsa_object_embedded_offset": 0x16a8,
                           "limit": "Source checkpoint models display and scheduler; it does not serialize native controller object bytes."}}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=NATIVE)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--old", type=Path, default=OLD)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.native, args.source, args.old)
    if args.out.exists():
        parser.error("Fresh output path required")
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({"residual_difference_n": result["residual"]["difference_n"],
                      "vectors_exact_rows": {k: v["bitwise_equal_rows"]
                                             for k, v in result["vectors"].items()},
                      "scalars_exact_rows": {k: v["bitwise_equal_rows"]
                                             for k, v in result["scalars"].items()}}))


if __name__ == "__main__":
    main()
