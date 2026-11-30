"""Use retained adaptive history to bound the Sport225 Case-5 divergence.

The previous-previous mean at scheduled step 112 is the aggregate sampled at
step 107, given this invocation's every-four-step scheduler phase. This is
an observational bound, not the cause or the first differing operation.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct


ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "tyres/output/reconstruction/sport225-case5-counter127-native-20261130"
OLD = ROOT / "tyres/output/reconstruction/sport225-case5-counter127-conditional-comparison-20261130.json"
NORMALIZED = ROOT / "tyres/output/reconstruction/sport225-case5-control-normalization-20261130.json"
MANIFEST_SHA = "7fd90f4cecc54208a4a17f9c59d0d3ff9aed26fd20c816d0ad6528a26b4f6e0a"
OLD_SHA = "0ef3665d68643f5834216cb6a18d9edf1b93606f39918a52c3e96e820535747a"
NORMALIZED_SHA = "f8fb1ee2a6ee5c9cf2210d75ec85cd8f12d03c80124e2a7ea977a6a912821202"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit() -> dict:
    if (_sha(NATIVE / "manifest.json") != MANIFEST_SHA or
            _sha(OLD) != OLD_SHA or _sha(NORMALIZED) != NORMALIZED_SHA):
        raise ValueError("Retained native or normalized replay identity changed")
    old = json.loads(OLD.read_text(encoding="utf-8"))
    normalized = json.loads(NORMALIZED.read_text(encoding="utf-8"))
    if (old["identity"]["midpoint_manifest_sha256"] != MANIFEST_SHA or
            normalized["native_manifest_sha256"] != MANIFEST_SHA or
            normalized["global_counter_delta"] != -1000 or
            normalized["first_source_contact_step"] is not None or
            normalized["width_changed"] or normalized["patch_force_changed"] or
            normalized["sampled_steps"][-4:] != [99, 103, 107, 111]):
        raise ValueError("Case-5 scheduler or source-control assumptions changed")
    selected = {row["phase"]: row for row in old["comparisons"]}
    o97, o112 = (selected[f"counter{step}_scheduled"] for step in (97, 112))
    n97, n112 = normalized["observations"]
    if (n97["step"] != 97 or n112["step"] != 112 or
            any(row["global_counter"] != row["native_global_counter"] or
                row["plane_offset"] != row["native_plane_offset"] for row in (n97, n112)) or
            any(v["exact"] != v["components"] for v in n97["vectors"].values()) or
            any(v["exact"] != 0 for v in n112["vectors"].values()) or
            not o97["scalars"]["previous_previous_mean"]["exact"]):
        raise ValueError("Expected exact anchor and divergent normalized endpoint")
    raw = (NATIVE / "counter112_scheduled.bin").read_bytes()
    global_counter = struct.unpack_from("<I", raw, 0x2b8)[0]
    native_previous_previous = struct.unpack_from("<d", raw, 0x2a8)[0]
    if (global_counter != n112["native_global_counter"] or
            global_counter & 3 != 1 or
            native_previous_previous != o112["scalars"]["previous_previous_mean"]["native"]):
        raise ValueError("Native history phase/value mismatch")
    source_previous_previous = o112["scalars"]["previous_previous_mean"]["source"]
    if source_previous_previous == native_previous_previous:
        raise ValueError("No retained step-107 mean discrepancy")
    return {
        "native_manifest_sha256": MANIFEST_SHA,
        "original_comparison_sha256": OLD_SHA,
        "normalized_replay_sha256": NORMALIZED_SHA,
        "sampled_steps_after_anchor": [99, 103, 107, 111],
        "step112_previous_previous_mean_origin": 107,
        "step107_source_mean_n": source_previous_previous,
        "step107_native_mean_n": native_previous_previous,
        "first_divergent_adaptive_mean_sample_bound": [99, 107],
        "scope": "Inferred aggregate-history bound from exact step97, native step112 history and source same-phase replay; forces and integrated positions at native step107 are unobserved",
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, allow_nan=False))
