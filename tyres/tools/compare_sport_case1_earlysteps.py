"""Compare phase-aligned native and independent source Sport225 Case-1 states."""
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

from capture_rf2_sport_case1_earlysteps import (  # noqa: E402
    NODES, PACKET_BYTES, STATE_COUNT, STATE_OFFSET, validate_capture,
)
from capture_source_sport_case1_earlysteps import validate as validate_source  # noqa: E402

FIELDS = {"stored_force": (0, "forces"), "velocity": (0x18, "velocities"),
          "position": (0x30, "positions")}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare_vector(native: bytes, source: list, offset: int) -> dict:
    if len(native) != PACKET_BYTES or len(source) != STATE_COUNT:
        raise ValueError("Native/source Case-1 vector dimensions")
    changed = [0, 0]
    max_diff = [0.0, 0.0]
    first = None
    for i, row in enumerate(source):
        if not isinstance(row, list) or len(row) != 3 or not all(
                isinstance(x, (int, float)) and math.isfinite(x) for x in row):
            raise ValueError("Nonfinite or malformed source vector")
        start = STATE_OFFSET + i * 0xB0 + offset
        raw = native[start:start + 24]
        target = struct.pack("<3d", *row)
        if raw == target:
            continue
        section = int(i >= 2 * NODES)
        changed[section] += 1
        values = struct.unpack("<3d", raw)
        max_diff[section] = max(max_diff[section], *(abs(a - b) for a, b in zip(values, row)))
        if first is None:
            first = {"index": i, "native": list(values), "source": row}
    return {"bitwise_equal_rows": STATE_COUNT - sum(changed),
            "changed_active_rows": changed[0],
            "changed_inactive_rows": changed[1],
            "max_abs_active_component": max_diff[0],
            "max_abs_inactive_component": max_diff[1],
            "first_difference": first}


def compare_active_previous(native: bytes, source: bytes) -> dict:
    if len(native) != PACKET_BYTES or len(source) != 2 * NODES * 24:
        raise ValueError("Active previous-force dimensions")
    changed = []
    largest = 0.0
    for i in range(2 * NODES):
        raw = native[STATE_OFFSET + i * 0xB0 + 0x98:
                     STATE_OFFSET + i * 0xB0 + 0xB0]
        expected = source[i * 24:(i + 1) * 24]
        if raw != expected:
            changed.append(i)
            a, b = struct.unpack("<3d", raw), struct.unpack("<3d", expected)
            largest = max(largest, *(abs(x - y) for x, y in zip(a, b)))
    return {"bitwise_equal_rows": 2 * NODES - len(changed),
            "changed_rows": len(changed),
            "max_abs_component": largest,
            "first_difference_index": changed[0] if changed else None}


def compare(native_dir: Path, source_dir: Path) -> dict:
    before = json.loads((native_dir / "before.json").read_text(encoding="utf-8"))
    native = validate_capture(native_dir, before)
    source = validate_source(source_dir)
    if source["points"] != [p["local_completed_steps"] for p in native["pairs"]]:
        raise ValueError("Native/source completed-step points differ")
    source_rows = {(r["completed_steps"], r["phase"]): r for r in source["rows"]}
    rows = []
    for pair in native["pairs"]:
        step = pair["local_completed_steps"]
        for n in pair["phases"]:
            native_phase = n["phase"]
            source_phase = "exit" if native_phase == "exit" else "scheduled_model"
            s = source_rows[step, source_phase]
            raw = (native_dir / f"counter{pair['counter']}_{native_phase}.bin").read_bytes()
            with gzip.open(source_dir / f"step{step:03d}-{source_phase}.state.json.gz", "rt") as handle:
                state = json.load(handle)
            if state["iteration"] != step:
                raise ValueError("Source checkpoint step")
            vectors = {name: compare_vector(raw, state[source_name], offset)
                       for name, (offset, source_name) in FIELDS.items()}
            previous = (source_dir / f"step{step:03d}-{source_phase}.active-previous-force.f64le").read_bytes()
            rows.append({"completed_steps": step, "native_phase": native_phase,
                         "source_phase": source_phase,
                         "force_error_exact": n["computed_convergence"]["error_n"] == s["combined_error_n"],
                         "ramp_exact": n["ramp"] == s["ramp"],
                         "damping_exact": n["damping"] == s["damping"],
                         "vectors": vectors,
                         "active_previous_force": compare_active_previous(raw, previous)})
    return {"schema": 1,
            "native_manifest_sha256": digest(native_dir / "manifest.json"),
            "source_manifest_sha256": digest(source_dir / "manifest.json"),
            "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_dir", type=Path)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = compare(args.native_dir, args.source_dir)
    output = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.write_text(output, encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
