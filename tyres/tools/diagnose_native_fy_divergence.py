"""Locate the spatial pattern of a native/offline Fy trajectory difference.

This runs the existing same-state replay and retains only its final force
assembly. It reads a completed bounded capture; it never attaches to tTool.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path

import compare_native_fy_trajectory as replay


def diagnose(folder: Path, tgm: Path) -> dict:
    original = replay.nonaxisymmetric_step
    last = None
    steps = 0

    def observe(*args, **kwargs):
        nonlocal last, steps
        steps += 1
        kwargs["capture_stages"] = steps == 32
        last = original(*args, **kwargs)
        return last

    replay.nonaxisymmetric_step = observe
    try:
        report = replay.replay_steps(folder, tgm, 32)
    finally:
        replay.nonaxisymmetric_step = original
    if steps != 32 or last is None:
        raise AssertionError("Expected 32 replay steps")
    _, _, native_rows, _, _ = replay.read_phase(folder, "after32")
    predicted = last.state.forces
    errors = []
    for index, (guess, row) in enumerate(zip(predicted, native_rows)):
        error = math.dist(guess, row[:3])
        errors.append((error, index))
    errors.sort(reverse=True)
    profile_hist = Counter(index % 69 for error, index in errors if error > 1e-3)
    sector_hist = Counter(index // 138 for error, index in errors if error > 1e-3)
    def location(index):
        return {"index": index, "section": index // 138,
                "layer": (index // 69) % 2, "profile": index % 69}
    top = []
    for error, index in errors[:30]:
        native = native_rows[index][:3]
        top.append({**location(index), "error_n": error,
                    "native_force_n": native, "offline_force_n": predicted[index]})
    node = 4070
    stages = {name: values[node] for name, values in last.assembly.stages.items()}
    return {"native_raw_sha256": report["native_raw_sha256"],
            "max_error_n": errors[0][0], "top30": top,
            "nodes_above_1mN": sum(error > 1e-3 for error, _ in errors),
            "profile_hist_above_1mN": dict(sorted(profile_hist.items())),
            "sector_hist_above_1mN": dict(sorted(sector_hist.items())),
            "node4070_offline_stages_n": stages,
            "limit": "Only final native total force is available; stage attribution remains unmeasured"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = diagnose(args.folder, args.tgm)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"max_error_n": result["max_error_n"],
                      "nodes_above_1mN": result["nodes_above_1mN"],
                      "top10": result["top30"][:10]}, indent=2))


if __name__ == "__main__":
    main()
