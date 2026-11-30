"""Compare native original-grid case 144 with source record 28 and diagnostics."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA
from capture_rf2_sport_full_grid_matrix import (
    COMPACT_SHA, GRID_INDEX, RECORD_STRIDE, SOURCE, SOURCE_SHA,
    TARGET_INPUT_SHA, TEST_ID, source_lookup,
)
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA as ONE_TGM_SHA
from capture_rf2_sport_two_pressure_matrix import TGM_SHA as TWO_TGM_SHA
from compare_native_qsa_captures import read_capture


def field_deltas(x, y) -> dict:
    if len(x) != len(y) or any(not math.isfinite(v) for v in (*x, *y)):
        raise ValueError("Invalid field comparison")
    d = [b - a for a, b in zip(x, y)]
    return {"count": len(d), "changed": sum(v != 0.0 for v in d),
            "max_absolute_difference": max(map(abs, d), default=0.0)}


def groups(packet: dict) -> dict:
    record = packet["record"]
    return {"matrix": packet["observation"]["matrix_row_major"],
            "inverse12": packet["observation"]["stored_inverse12"],
            "header24": struct.unpack_from("<24d", record),
            "nodes196": struct.unpack_from("<196d", record, 192)}


def compare_pair(a: dict, b: dict) -> dict:
    x, y = groups(a), groups(b)
    return {"left_record_sha256": a["record_sha256"],
            "right_record_sha256": b["record_sha256"],
            "record_byte_equal": a["record"] == b["record"],
            "fields": {key: field_deltas(x[key], y[key]) for key in x}}


def compare(onepoint: Path, full_grid: Path, two_pressure: Path | None = None) -> dict:
    one, full = read_capture(onepoint), read_capture(full_grid)
    if (one["manifest"].get("source_sha256") != EXE_SHA or
            full["manifest"].get("source_sha256") != EXE_SHA or
            one["manifest"].get("tgm_sha256") != ONE_TGM_SHA or
            full["manifest"].get("tgm_sha256") != SOURCE_SHA or
            one["manifest"].get("compact_lookup_sha256") != TARGET_INPUT_SHA or
            full["manifest"].get("compact_lookup_sha256") != COMPACT_SHA or
            full["manifest"].get("compact_target_input_sha256") != TARGET_INPUT_SHA):
        raise ValueError("Exact Sport source or loaded target input mismatch")
    if one["before"]["pid"] == full["before"]["pid"]:
        raise ValueError("Distinct native processes required")
    a, b = one["observation"], full["observation"]
    if ((a["test_id"], a["grid_index"], a["axis_counts"]) != (4, 0, [1, 1, 1]) or
            (b["test_id"], b["grid_index"], b["axis_counts"]) != (TEST_ID, GRID_INDEX, [5, 3, 4])):
        raise ValueError("Wrong native cases or grids")
    condition = ("pressure_pa", "temperature_k", "angular_speed_rad_s", "mass_kg", "nodes")
    if tuple(a[k] for k in condition) != tuple(b[k] for k in condition):
        raise ValueError("Target operating point differs")
    for key in ("nodes", "layers", "sections", "total_mass", "ring_mass"):
        if one["before"].get(key) != full["before"].get(key):
            raise ValueError(f"Native geometry initialization differs: {key}")
    source_record = source_lookup(SOURCE)[GRID_INDEX*RECORD_STRIDE:(GRID_INDEX+1)*RECORD_STRIDE]
    if len(source_record) != len(full["record"]) or len(source_record) != 1760:
        raise ValueError("Source/native target record shape")
    source_groups = {"inverse12": struct.unpack_from("<12d", source_record, 96),
                     "header24": struct.unpack_from("<24d", source_record),
                     "nodes196": struct.unpack_from("<196d", source_record, 192)}
    full_groups = groups(full)
    result = {"source_exe_sha256": EXE_SHA,
              "source_tgm_sha256": SOURCE_SHA,
              "target_input_record_sha256": TARGET_INPUT_SHA,
              "onepoint_pid": one["before"]["pid"],
              "full_grid_pid": full["before"]["pid"],
              "full_grid_raw_sha256": full["raw_sha256"],
              "condition": {k: b[k] for k in condition},
              "full_vs_onepoint": compare_pair(one, full),
              "full_vs_historical_source": {
                  "record_byte_equal": source_record == full["record"],
                  "fields": {key: field_deltas(source_groups[key], full_groups[key])
                             for key in source_groups}},
              "limitation": "Source record lacks generating executable and scheduler history"}
    if two_pressure is not None:
        two = read_capture(two_pressure)
        t = two["observation"]
        if (two["manifest"].get("source_sha256") != EXE_SHA or
                two["manifest"].get("tgm_sha256") != TWO_TGM_SHA or
                two["manifest"].get("compact_target_input_sha256") != TARGET_INPUT_SHA or
                (t["test_id"], t["grid_index"], t["axis_counts"]) != (9, 1, [2, 1, 1]) or
                tuple(t[k] for k in condition) != tuple(b[k] for k in condition)):
            raise ValueError("Two-pressure comparison identity")
        result["full_vs_two_pressure"] = compare_pair(two, full)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("onepoint", type=Path)
    parser.add_argument("full_grid", type=Path)
    parser.add_argument("--two-pressure", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.onepoint, args.full_grid, args.two_pressure),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
