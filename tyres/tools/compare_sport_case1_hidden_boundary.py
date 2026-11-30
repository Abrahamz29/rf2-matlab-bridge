"""Read-only hidden-state audit of retained Sport225 Case-1 first boundary."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case1_first_display import (  # noqa: E402
    STATE_COUNT, STATE_OFFSET, validate_capture,
)
from capture_source_sport_case1_boundary1000 import validate as validate_source  # noqa: E402


def _compare_scalar_rows(native: bytes, source: bytes, offset: int) -> dict:
    if len(source) != STATE_COUNT * 8:
        raise ValueError("Source scalar vector dimensions")
    differences = []
    max_difference = 0.0
    for i in range(STATE_COUNT):
        start = STATE_OFFSET + i * 0xB0 + offset
        native_raw = native[start:start + 8]
        source_raw = source[i * 8:(i + 1) * 8]
        if native_raw != source_raw:
            differences.append(i)
            a, b = struct.unpack("<d", native_raw)[0], struct.unpack("<d", source_raw)[0]
            max_difference = max(max_difference, abs(a - b))
    return {"bitwise_equal_rows": STATE_COUNT - len(differences),
            "changed_active_rows": sum(i < 98 for i in differences),
            "changed_inactive_rows": sum(i >= 98 for i in differences),
            "max_abs_difference": max_difference,
            "first_differing_index": differences[0] if differences else None}


def _scalar(source: float, native: bytes, offset: int) -> dict:
    a = struct.pack("<d", source)
    b = native[offset:offset + 8]
    return {"bitwise_equal": a == b, "source": source,
            "native": struct.unpack("<d", b)[0]}


def compare(native_dir: Path, source_dir: Path) -> dict:
    before = json.loads((native_dir / "before.json").read_text(encoding="utf-8"))
    validate_capture(native_dir, before)
    source_report = validate_source(source_dir)
    if source_report["source_provenance"]["display_start"] not in (20, 22):
        raise ValueError("Retained source display start required")
    phases = ((1000, "exit", "counter999_exit"),
              (1000, "after_display_model", "counter999_scheduled"),
              (1001, "exit", "counter1000_exit"),
              (1001, "scheduled_model", "counter1000_scheduled"))
    rows = []
    source_states = {}
    native_packets = {}
    for step, phase, native_stem in phases:
        raw = (native_dir / f"{native_stem}.bin").read_bytes()
        with gzip.open(source_dir / f"step{step}-{phase}.state.json.gz", "rt") as handle:
            state = json.load(handle)
        contact = (source_dir / f"step{step}-{phase}.contact.f64le").read_bytes()
        masses = struct.pack(f"<{STATE_COUNT}d", *state["masses"])
        header = raw[:0x2A0]
        row = {"step": step, "source_phase": phase, "native_stem": native_stem,
               "contact": _compare_scalar_rows(raw, contact, 0x90),
               "mass": _compare_scalar_rows(raw, masses, 0x48),
               "plane_offset": _scalar(state["plane_offset"], header, 0x88),
               "width_parameter": _scalar(state["width_parameter"], header, 0xB0),
               "patch_force": [_scalar(value, header, 0xB8 + i * 8)
                               for i, value in enumerate(state["patch_force"])],
               "ramp": _scalar(state["ramp"], header, 0x18),
               "damping": _scalar(state["damping"], header, 0x28),
               "qsa_symmetric": bool(header[0x40])}
        rows.append(row)
        source_states[step, phase] = state
        native_packets[step, phase] = raw
    first = source_states[1000, "exit"]
    second = source_states[1000, "after_display_model"]
    native_first = native_packets[1000, "exit"]
    native_second = native_packets[1000, "after_display_model"]
    native_other_changed = sum(
        native_first[STATE_OFFSET + i * 0xB0 + 0x50:STATE_OFFSET + i * 0xB0 + 0x90] !=
        native_second[STATE_OFFSET + i * 0xB0 + 0x50:STATE_OFFSET + i * 0xB0 + 0x90]
        for i in range(STATE_COUNT))
    return {"schema": 1, "rows": rows,
            "first_getter_hidden_transition": {
                "source_bulk_rotations_unchanged": first["bulk_rotations"] == second["bulk_rotations"],
                "source_static_coefficients_unchanged": first["static_coefficients"] == second["static_coefficients"],
                "native_other_state_rows_changed": native_other_changed,
                "native_contact_rows_changed": sum(
                    native_first[STATE_OFFSET + i * 0xB0 + 0x90:STATE_OFFSET + i * 0xB0 + 0x98] !=
                    native_second[STATE_OFFSET + i * 0xB0 + 0x90:STATE_OFFSET + i * 0xB0 + 0x98]
                    for i in range(STATE_COUNT))},
            "limits": ["Native bulk/tetra records and profile coefficients were not captured at these phases.",
                       "Controller display counter is not contained in the first-boundary packet; a separate native recorder observed entry 20 and expansion at step 4000."]}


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
