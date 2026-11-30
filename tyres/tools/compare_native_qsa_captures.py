"""Compare two exact-source, completed native QSA matrix packets.

The comparison separates a rerun's compliance matrix, stored inverse and
compact lookup record. Equal input hashes and axes are required; equal output
does not by itself establish physical tyre validity.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct


def read_capture(directory: Path) -> dict:
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    observation = json.loads((directory / "observation.json").read_text(encoding="utf-8"))
    before_raw = (directory / "before.json").read_bytes()
    before = json.loads(before_raw)
    ranges = json.loads((directory / "matrix-ranges.json").read_text(encoding="utf-8"))
    raw = (directory / "matrix.bin").read_bytes()
    raw_sha = hashlib.sha256(raw).hexdigest()
    if (manifest.get("observation") != observation or
            observation.get("raw_sha256") != raw_sha or
            ranges.get("sha256") != raw_sha or
            ranges.get("kind") != "matrix" or
            ranges.get("test_id") != observation.get("test_id") or
            ranges.get("grid_index") != observation.get("grid_index")):
        raise ValueError(f"Unbound native packet: {directory}")
    selected = [entry for entry in ranges["ranges"] if entry["label"] == "lookup_record"]
    if len(selected) != 1:
        raise ValueError("Exactly one lookup record range required")
    offset, size = selected[0]["offset"], selected[0]["size"]
    if offset < 0 or size <= 0 or offset + size > len(raw):
        raise ValueError("Lookup range outside raw packet")
    record = raw[offset:offset + size]
    if size < 192 or (size - 192) % 32:
        raise ValueError("Unexpected compact lookup record shape")
    if (before.get("source_sha256") != manifest.get("source_sha256") or
            before.get("tgm_sha256") != manifest.get("tgm_sha256") or
            before.get("step_counter") != 0xFFFFFFFF or
            any(before.get("ui_flags", {}).values())):
        raise ValueError("Source, TGM or virgin QSA state differs from capture")
    scheduler = before.get("automatic_scheduler", {})
    zero_history = {"previous_mean": 0.0, "previous_previous_mean": 0.0,
                    "reference_mean": 0.0, "counter": 0, "stagnant_samples": 0}
    if (not scheduler.get("adaptive_history_stable") or
            scheduler.get("before", {}).get("adaptive_history") != zero_history or
            scheduler.get("after", {}).get("adaptive_history") != zero_history):
        raise ValueError("Nonvirgin adaptive scheduler")
    if type(before.get("pid")) is not int or before["pid"] <= 0:
        raise ValueError("Missing native PID")
    return dict(manifest=manifest, observation=observation, before=before,
                before_sha256=hashlib.sha256(before_raw).hexdigest(), record=record,
                record_sha256=hashlib.sha256(record).hexdigest(), raw_sha256=raw_sha)


def compare(left: Path, right: Path) -> dict:
    a, b = read_capture(left), read_capture(right)
    identities = ("source_sha256", "tgm_sha256", "compact_lookup_sha256")
    if any(a["manifest"].get(key) != b["manifest"].get(key) for key in identities):
        raise ValueError("Input identity differs")
    if a["before"]["pid"] == b["before"]["pid"]:
        raise ValueError("Repeat requires a distinct fresh process")
    for key in ("nodes", "layers", "sections", "total_mass", "ring_mass"):
        if a["before"].get(key) != b["before"].get(key):
            raise ValueError(f"Native initialization differs: {key}")
    obs_keys = ("test_id", "grid_index", "axis_counts", "pressure_pa",
                "temperature_k", "angular_speed_rad_s", "mass_kg", "nodes")
    if any(a["observation"].get(key) != b["observation"].get(key) for key in obs_keys):
        raise ValueError("Captured condition differs")
    if len(a["record"]) != len(b["record"]):
        raise ValueError("Lookup record length differs")
    fields = {}
    for label, x, y in (
        ("matrix", a["observation"]["matrix_row_major"], b["observation"]["matrix_row_major"]),
        ("inverse12", a["observation"]["stored_inverse12"], b["observation"]["stored_inverse12"]),
        ("lookup_header24", struct.unpack_from("<24d", a["record"]), struct.unpack_from("<24d", b["record"])),
        ("lookup_nodes", struct.unpack_from(f"<{(len(a['record']) - 192) // 8}d", a["record"], 192),
         struct.unpack_from(f"<{(len(b['record']) - 192) // 8}d", b["record"], 192)),
    ):
        if len(x) != len(y) or not all(math.isfinite(v) for v in (*x, *y)):
            raise ValueError(f"Invalid {label} values")
        delta = [v2 - v1 for v1, v2 in zip(x, y)]
        fields[label] = dict(count=len(x), changed=sum(d != 0 for d in delta),
                             max_absolute_difference=max(map(abs, delta), default=0.0),
                             exact_equal=all(d == 0 for d in delta))
    return dict(input_sha256={key: a["manifest"].get(key) for key in identities},
                virgin_processes={"left_pid": a["before"]["pid"],
                                   "right_pid": b["before"]["pid"],
                                   "left_before_sha256": a["before_sha256"],
                                   "right_before_sha256": b["before_sha256"]},
                condition={key: a["observation"][key] for key in obs_keys},
                left_raw_sha256=a["raw_sha256"], right_raw_sha256=b["raw_sha256"],
                left_record_sha256=a["record_sha256"], right_record_sha256=b["record_sha256"],
                record_byte_equal=a["record"] == b["record"], fields=fields,
                limitation="Same-input repeatability only; no physical force validation")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.left, args.right), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
