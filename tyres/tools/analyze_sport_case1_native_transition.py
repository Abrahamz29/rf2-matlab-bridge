"""Audit the same-invocation Sport225 Case-0 return to Case-1 entry.

Only validated native packets are used. This does not infer source arithmetic.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct

from compare_sport_case1_entry_candidates import COUNT, OFFSET, STRIDE, _native


FIELDS = {"force": (0x00, 3), "velocity": (0x18, 3),
          "position": (0x30, 3), "mass": (0x48, 1),
          "contact_magnitude": (0x90, 1), "previous_force": (0x98, 3)}


def compare_field(before: bytes, after: bytes, offset: int, width: int) -> dict:
    exact, largest, first = 0, 0., None
    for node in range(COUNT):
        at = OFFSET + node * STRIDE + offset
        lhs = struct.unpack_from("<" + "d" * width, before, at)
        rhs = struct.unpack_from("<" + "d" * width, after, at)
        for axis, (a, b) in enumerate(zip(lhs, rhs)):
            if not math.isfinite(a) or not math.isfinite(b):
                raise ValueError(f"Nonfinite native value at node {node}, axis {axis}")
            if struct.pack("<d", a) == struct.pack("<d", b):
                exact += 1
            else:
                largest = max(largest, abs(a - b))
                if first is None:
                    first = {"node": node, "axis": axis, "case0": a, "case1": b}
    return {"exact": exact, "components": COUNT * width,
            "max_abs": largest, "first_mismatch": first}


def analyze(folder: Path, tgm: Path) -> dict:
    _, observation, entry_raw, before_sha, manifest_sha = _native(folder, tgm)
    success_raw = (folder / "case0-success.bin").read_bytes()
    if len(success_raw) != len(entry_raw) or len(entry_raw) != OFFSET + COUNT * STRIDE:
        raise ValueError("Native packet layout differs")
    c0, c1 = observation["case0_success"], observation["case1_entry"]
    completed = c0["completed_steps"]
    if (completed != c0["step"] + 1 or completed != c0["scheduler"]["counter"] or
            completed != c1["scheduler"]["counter"] or
            c0["thread"] != c1["thread"] or
            c0["state_begin"] != c1["state_begin"]):
        raise ValueError("Native Case-0 to Case-1 chronology differs")
    fields = {name: compare_field(success_raw, entry_raw, offset, width)
              for name, (offset, width) in FIELDS.items()}
    headers = {}
    for name, offset, width in (("ramp", 0x18, 1), ("damping", 0x28, 1),
                                ("pressure_pa", 0x48, 1), ("temperature_k", 0x60, 1),
                                ("plane_offset", 0x88, 1), ("selected_force", 0xC8, 3),
                                ("selected_torque", 0xE0, 3)):
        a = struct.unpack_from("<" + "d" * width, success_raw, offset)
        b = struct.unpack_from("<" + "d" * width, entry_raw, offset)
        headers[name] = {"case0": a[0] if width == 1 else a,
                         "case1": b[0] if width == 1 else b,
                         "exact": all(struct.pack("<d", x) == struct.pack("<d", y)
                                      for x, y in zip(a, b))}
    scheduler = {}
    for key, value in c0["scheduler"].items():
        other = c1["scheduler"]["stagnant_samples" if key == "stagnant" else key]
        scheduler[key] = {"case0": value, "case1": other, "exact": value == other}
    return {"identity": {"native_before_sha256": before_sha,
                         "native_manifest_sha256": manifest_sha,
                         "case0_packet_sha256": c0["packet_sha256"],
                         "case1_packet_sha256": c1["packet_sha256"]},
            "case0_completed_steps": completed, "thread": c0["thread"],
            "same_state_address": True, "native_force_calls_before_case1_step": c1["force_call_count"],
            "case0_completion": c0["computed_convergence"],
            "fields": fields, "header": headers, "scheduler": scheduler,
            "scope": "Two validated packets from one native tTool invocation. Field equality means binary64 bit equality; differences show state replacement/continuity but do not establish the source formula."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_entry", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = analyze(args.native_entry, args.tgm)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"case0_completed_steps": result["case0_completed_steps"],
                      "force_calls": result["native_force_calls_before_case1_step"],
                      "fields": {k: v["exact"] for k, v in result["fields"].items()}}))


if __name__ == "__main__":
    main()
