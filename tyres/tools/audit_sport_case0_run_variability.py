"""Audit two native Case-0 captures without assuming the first divergent step."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

STATE_OFFSET = 0x2D0
STATE_SIZE = 0xB0
STATE_COUNT = 11956
FIELDS = {"force": (0, 3), "velocity": (0x18, 3),
          "position": (0x30, 3), "mass": (0x48, 1),
          "previous_force": (0x98, 3)}


def _bits(value: float) -> bytes:
    return struct.pack("<d", value)


def _before_vectors(path: Path) -> tuple[dict, dict]:
    doc = json.loads(path.read_bytes())
    rows = doc["states"]
    if len(rows) != STATE_COUNT:
        raise ValueError(f"Invalid state count in {path}")
    vectors = {field: [tuple(_bits(v) for v in
                             (row[field] if isinstance(row[field], list)
                              else [row[field]])) for row in rows]
               for field in FIELDS}
    return doc, vectors


def _packet_vectors(path: Path) -> dict:
    raw = path.read_bytes()
    if len(raw) != STATE_OFFSET + STATE_COUNT * STATE_SIZE:
        raise ValueError(f"Invalid Case-0 packet size in {path}")
    vectors = {}
    for field, (offset, components) in FIELDS.items():
        vectors[field] = [tuple(raw[STATE_OFFSET + i * STATE_SIZE + offset + c * 8:
                                    STATE_OFFSET + i * STATE_SIZE + offset + (c + 1) * 8]
                                for c in range(components))
                          for i in range(STATE_COUNT)]
    return vectors


def _compare(left: dict, right: dict) -> dict:
    result = {}
    for field in FIELDS:
        a, b = left[field], right[field]
        row_diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
        scalar_diff = [(i, c) for i in row_diff for c, (x, y)
                       in enumerate(zip(a[i], b[i])) if x != y]
        result[field] = {"exact_rows": STATE_COUNT - len(row_diff),
                         "different_rows": len(row_diff),
                         "different_components": len(scalar_diff),
                         "first_different_row": row_diff[0] if row_diff else None,
                         "first_different_component": scalar_diff[0] if scalar_diff else None}
    return result


def audit(old: Path, fresh: Path) -> dict:
    old_before, old_idle = _before_vectors(old / "before.json")
    fresh_before, fresh_idle = _before_vectors(fresh / "before.json")
    static_keys = ("source_sha256", "tgm_sha256", "profile", "settings_f64",
                   "settings_u8", "automatic_scheduler", "selected_bulk",
                   "step_counter")
    report = {"old_before_sha256": hashlib.sha256((old / "before.json").read_bytes()).hexdigest(),
              "fresh_before_sha256": hashlib.sha256((fresh / "before.json").read_bytes()).hexdigest(),
              "idle_nonpointer_equal": {key: old_before[key] == fresh_before[key]
                                        for key in static_keys},
              "idle_vector_comparison": _compare(old_idle, fresh_idle),
              "old_idle_to_case0_start": _compare(
                  old_idle, _packet_vectors(old / "case0_start.bin")),
              "old_case0_start_to_counter0_exit": _compare(
                  _packet_vectors(old / "case0_start.bin"),
                  _packet_vectors(old / "case0_counter0_exit.bin")),
              "old_to_fresh_counter3_exit": _compare(
                  _packet_vectors(old / "case0_counter3_exit.bin"),
                  _packet_vectors(fresh / "counter3_exit.bin"))}
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path)
    parser.add_argument("fresh", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.old, args.fresh), indent=2))


if __name__ == "__main__":
    main()
