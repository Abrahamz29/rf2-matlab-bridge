"""Compare an idle pre-step contact list with a raw collision-leave topology.

This proves observed list growth across the bounded native step.  It does not
attribute an append to an individual candidate without its pre/post barrier.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

from rf2_linked_contact_topology import decode_topology


def _load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def compare_growth(capture_dir: Path):
    before = _load_json(capture_dir / "before.json")
    manifest = _load_json(capture_dir / "manifest.json")
    if (before["source_sha256"], before["tgm_sha256"]) != (
        manifest["source_sha256"], manifest["tgm_sha256"]
    ):
        raise ValueError("Pre-step source identity differs from native capture")

    entry = before["runtime_contacts"]
    runtime = entry["runtime"]
    if runtime != manifest["configuration"]["runtime"]:
        raise ValueError("Pre-step runtime pointer differs from native capture")
    if entry["pool_count"] != 504:
        raise ValueError("Unexpected native pool capacity")
    previous = entry["contacts"]
    if len(previous) != entry["active_count"]:
        raise ValueError("Incomplete pre-step active list")
    previous_ids = [row["pool_index"] for row in previous]
    if len(set(previous_ids)) != len(previous_ids) or any(
        row["active_index"] != index or not 0 <= row["pool_index"] < 504
        for index, row in enumerate(previous)
    ):
        raise ValueError("Invalid pre-step active indices")
    previous_depths = [row["candidate_depth_c0"] for row in previous]
    if not all(math.isfinite(depth) for depth in previous_depths):
        raise ValueError("Nonfinite pre-step collision depth")

    selected = [
        row for row in manifest["contact_topology"]
        if (row["phase"], row["edge"]) == ("collision", "leave")
    ]
    if len(selected) != 1:
        raise ValueError("Expected one collision-leave topology")
    phase = selected[0]
    ordinal = phase["boundary_sequence"]
    metadata = _load_json(capture_dir / f"topology-{ordinal:03d}-ranges.json")
    raw = (capture_dir / f"topology-{ordinal:03d}.bin").read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != phase["raw_sha256"] or len(raw) != metadata["total_bytes"]:
        raise ValueError("Raw topology does not match its manifest")
    decoded = decode_topology(metadata, raw, runtime, manifest["thread"])
    if json.loads(json.dumps(decoded["contacts"])) != phase["contacts"]:
        raise ValueError("Manifest topology differs from fresh raw decode")

    after_ids = [row["pool_index"] for row in decoded["contacts"]]
    before_set, after_set = set(previous_ids), set(after_ids)
    added = [contact for contact in after_ids if contact not in before_set]
    removed = [contact for contact in previous_ids if contact not in after_set]
    retained = [contact for contact in after_ids if contact in before_set]
    all_pre_depths_positive = all(depth > 0 for depth in previous_depths)
    return {
        "source_sha256": before["source_sha256"],
        "tgm_sha256": before["tgm_sha256"],
        "runtime": runtime,
        "native_thread": manifest["thread"],
        "raw_collision_sha256": digest,
        "before_active_count": len(previous_ids),
        "collision_leave_active_count": len(after_ids),
        "before_pool_indices": previous_ids,
        "collision_leave_pool_indices": after_ids,
        "added_pool_indices": added,
        "added_contacts": [
            {
                "pool_index": row["pool_index"],
                "active_index": row["active_index"],
                "candidate_depth_m": row["candidate_depth"],
                "packed_states": row["packed_states"],
                "descriptor_sha256": row["descriptor_sha256"],
            }
            for row in decoded["contacts"] if row["pool_index"] in added
        ],
        "removed_pool_indices": removed,
        "retained_order_preserved": retained == [p for p in previous_ids if p in after_set],
        "all_pre_depths_positive": all_pre_depths_positive,
        "pre_depth_range_m": [min(previous_depths), max(previous_depths)] if previous_depths else None,
        "scope": "idle pre-step to native collision leave; individual candidate append and multi-step persistence unobserved",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = compare_growth(args.capture_dir)
    payload = json.dumps(report, indent=2) + "\n"
    if args.out:
        if args.out.exists():
            parser.error("Output must be a fresh path")
        args.out.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")


if __name__ == "__main__":
    main()
