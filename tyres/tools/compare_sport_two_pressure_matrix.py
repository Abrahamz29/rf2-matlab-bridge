"""Compare completed Sport225 case 9 against the virgin one-point case 4."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA
from capture_rf2_sport_two_pressure_matrix import (
    COMPACT_SHA, TARGET_INPUT_SHA, TGM_SHA as TWO_TGM_SHA,
)
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA as ONE_TGM_SHA
from compare_native_qsa_captures import read_capture


def compare(onepoint: Path, two_pressure: Path) -> dict:
    a, b = read_capture(onepoint), read_capture(two_pressure)
    if ((a["manifest"].get("source_sha256"), b["manifest"].get("source_sha256")) !=
            (EXE_SHA, EXE_SHA) or
            a["manifest"].get("tgm_sha256") != ONE_TGM_SHA or
            b["manifest"].get("tgm_sha256") != TWO_TGM_SHA or
            a["manifest"].get("compact_lookup_sha256") != TARGET_INPUT_SHA or
            b["manifest"].get("compact_lookup_sha256") != COMPACT_SHA or
            b["manifest"].get("compact_target_input_sha256") != TARGET_INPUT_SHA):
        raise ValueError("Exact Sport source and matching target input required")
    if a["before"]["pid"] == b["before"]["pid"]:
        raise ValueError("Distinct fresh processes required")
    for key in ("nodes", "layers", "sections", "total_mass", "ring_mass"):
        if a["before"].get(key) != b["before"].get(key):
            raise ValueError(f"Geometry initialization differs: {key}")
    ax = a["observation"]
    bx = b["observation"]
    if ((ax["test_id"], ax["grid_index"], ax["axis_counts"]) != (4, 0, [1, 1, 1]) or
            (bx["test_id"], bx["grid_index"], bx["axis_counts"]) != (9, 1, [2, 1, 1]) or
            tuple(ax[key] for key in ("pressure_pa", "temperature_k", "angular_speed_rad_s", "mass_kg", "nodes")) !=
            tuple(bx[key] for key in ("pressure_pa", "temperature_k", "angular_speed_rad_s", "mass_kg", "nodes"))):
        raise ValueError("Target operating point differs")
    if len(a["record"]) != 1760 or len(b["record"]) != 1760:
        raise ValueError("Compact record size differs")
    fields = {}
    for name, x, y in (
        ("matrix", ax["matrix_row_major"], bx["matrix_row_major"]),
        ("inverse12", ax["stored_inverse12"], bx["stored_inverse12"]),
        ("lookup_header24", struct.unpack_from("<24d", a["record"]),
         struct.unpack_from("<24d", b["record"])),
        ("lookup_nodes", struct.unpack_from("<196d", a["record"], 192),
         struct.unpack_from("<196d", b["record"], 192)),
    ):
        if len(x) != len(y) or any(not math.isfinite(v) for v in (*x, *y)):
            raise ValueError(f"Invalid {name} values")
        changes = [v2 - v1 for v1, v2 in zip(x, y)]
        fields[name] = {"count": len(x), "changed": sum(v != 0.0 for v in changes),
                        "max_absolute_difference": max(map(abs, changes), default=0.0)}
    return {"onepoint_pid": a["before"]["pid"], "two_pressure_pid": b["before"]["pid"],
            "source_exe_sha256": EXE_SHA,
            "shared_target_input_record_sha256": TARGET_INPUT_SHA,
            "target_condition": {key: ax[key] for key in
                                 ("pressure_pa", "temperature_k", "angular_speed_rad_s", "mass_kg", "nodes")},
            "onepoint_raw_sha256": a["raw_sha256"],
            "two_pressure_raw_sha256": b["raw_sha256"],
            "onepoint_output_record_sha256": a["record_sha256"],
            "two_pressure_output_record_sha256": b["record_sha256"],
            "output_record_byte_equal": a["record"] == b["record"],
            "fields": fields,
            "limitation": "One preceding pressure point only; does not reproduce original 60-point scheduler history"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("onepoint", type=Path)
    parser.add_argument("two_pressure", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.onepoint, args.two_pressure), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
