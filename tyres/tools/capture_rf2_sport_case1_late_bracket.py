"""Capture a matched Sport225 Case-1 drift bracket from 10,000 to 18,000.

Arm on fresh idle tTool with the pinned one-point TGM loaded. The caller
starts Run Automated only after ARMED. Detaches before integration 18,001.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import digest
from capture_rf2_sport_case1_20k import capture_probe as capture_bounded
from capture_rf2_sport_case1_entry import decode_case0_success, decode_entry
from capture_rf2_sport_case1_intermediate import (
    PACKET_BYTES as BASE_BYTES, decode_intermediate, scheduler_transition,
)

COUNTERS = (9999, 10000, 10099, 10999, 11999, 13999, 15999, 17999)
NO_DISPLAY = (10000, 10099)
EXPANSIONS = (9999, 17999)
BULK_SECTIONS = (0, 1, 121)
CELL_SIZE = 0xBF8
CELLS_PER_SECTION = 48
BULK_BYTES = len(BULK_SECTIONS) * CELLS_PER_SECTION * CELL_SIZE
PACKET_BYTES = BASE_BYTES + BULK_BYTES


def decode_late(meta: dict, raw: bytes, before: dict,
                counter: int, phase: str) -> dict:
    stem = f"counter{counter}_{phase}"
    ranges = meta.get("ranges")
    if (len(raw) != PACKET_BYTES or meta.get("total_bytes") != PACKET_BYTES or
            meta.get("sha256") != digest(raw) or
            not isinstance(ranges, list) or len(ranges) != 4 or
            ranges[3].get("label") != "selected_bulk" or
            ranges[3].get("offset") != BASE_BYTES or
            ranges[3].get("size") != BULK_BYTES or
            ranges[3].get("address") != meta.get("cells_begin") or
            meta.get("selected_sections") != list(BULK_SECTIONS) or
            meta.get("cell_size") != CELL_SIZE or
            meta.get("cells_per_section") != CELLS_PER_SECTION):
        raise ValueError(f"{stem} selected-bulk packet shape/hash")
    header = raw[:0x2A0]
    cells_begin, cells_end = struct.unpack_from("<QQ", header, 0x168)
    if (cells_begin != int(meta["cells_begin"], 16) or
            cells_end - cells_begin != 122 * CELLS_PER_SECTION * CELL_SIZE):
        raise ValueError(f"{stem} selected-bulk allocation")
    base = raw[:BASE_BYTES]
    base_meta = {**meta, "ranges": ranges[:3], "total_bytes": BASE_BYTES,
                 "sha256": digest(base)}
    row = decode_intermediate(base_meta, base, before, counter, phase)
    row["packet_sha256"] = digest(raw)
    row["cells_begin"] = meta["cells_begin"]
    row["selected_bulk_sha256"] = digest(raw[BASE_BYTES:])
    row["selected_bulk_bytes"] = BULK_BYTES
    return row


def validate_capture(folder: Path, before: dict) -> dict:
    success_meta = json.loads((folder / "case0-success.json").read_text(encoding="utf-8"))
    entry_meta = json.loads((folder / "case1-entry-ranges.json").read_text(encoding="utf-8"))
    completion = json.loads((folder / "completion.json").read_text(encoding="utf-8"))
    case0 = decode_case0_success(success_meta,
                                 (folder / "case0-success.bin").read_bytes(), before)
    entry = decode_entry(entry_meta, (folder / "case1-entry.bin").read_bytes(), before)
    if (case0["completed_steps"] != 20000 or
            success_meta.get("display_counter") != 20 or
            entry_meta.get("display_counter") != 22 or
            len(case0["ui_getter_calls"]) != 40 or
            [(x["test_id"], x["step"]) for x in case0["ui_getter_calls"][:2]] !=
            [(0, 0xffffffff), (0, 0xffffffff)] or
            entry["force_call_count"] != 0 or
            len(entry["ui_getter_calls"]) != 42 or
            entry["ui_getter_calls"][:40] != case0["ui_getter_calls"] or
            [(x["test_id"], x["step"]) for x in entry["ui_getter_calls"][40:]] !=
            [(0, 19999), (0, 19999)] or
            entry["scheduler"]["counter"] != 20000 or
            case0["thread"] != entry["thread"] or
            case0["state_begin"] != entry["state_begin"] or
            case0["profile_begin"] != entry["profile_begin"]):
        raise ValueError("Unmatched Case-0/Case-1 counter-22 branch")
    pairs = []
    cells_begin = None
    for counter in COUNTERS:
        rows, packets = [], []
        for phase in ("exit", "scheduled"):
            stem = f"counter{counter}_{phase}"
            meta = json.loads((folder / f"{stem}-ranges.json").read_text(encoding="utf-8"))
            raw = (folder / f"{stem}.bin").read_bytes()
            row = decode_late(meta, raw, before, counter, phase)
            if cells_begin is None:
                cells_begin = row["cells_begin"]
            completed = counter + (phase == "scheduled")
            expected_getters = 42 + 2 * (completed // 1000)
            expected_display = 22 + completed // 1000
            calls = meta.get("ui_getter_calls")
            if (row["thread"] != entry["thread"] or
                    row["state_begin"] != entry["state_begin"] or
                    row["profile_begin"] != entry["profile_begin"] or
                    row["cells_begin"] != cells_begin or
                    row["scheduler"]["counter"] != 20000 + counter +
                    (phase == "scheduled") or
                    row["ui_getter_count"] != expected_getters or
                    row["display_counter"] != expected_display or
                    not isinstance(calls, list) or len(calls) != expected_getters or
                    calls[:42] != entry["ui_getter_calls"]):
                raise ValueError(f"{stem} run/display/getter chronology")
            rows.append(row)
            packets.append(raw)
        transition = scheduler_transition(
            packets[0][:BASE_BYTES], packets[1][:BASE_BYTES], counter,
            rows[0]["ui_getter_count"], rows[1]["ui_getter_count"],
            rows[0]["display_counter"], rows[1]["display_counter"],
            counters=COUNTERS, no_display_counter=NO_DISPLAY,
        )
        transition["selected_bulk_bytes_changed"] = sum(
            a != b for a, b in zip(packets[0][BASE_BYTES:], packets[1][BASE_BYTES:]))
        pairs.append({"counter": counter, "local_completed_steps": counter + 1,
                      "phases": rows, "scheduler_transition": transition})
    expansions = completion.get("display_expansions")
    if (completion.get("kind") != "complete" or completion.get("test_id") != 1 or
            completion.get("qsa") != before["qsa"] or
            completion.get("thread") != entry["thread"] or
            completion.get("steps_seen") != 18000 or
            completion.get("getter_count") != 78 or
            completion.get("force_call_count") != 0 or
            tuple(completion.get("counters", ())) != COUNTERS or
            not isinstance(expansions, list) or
            tuple(event.get("step") for event in expansions) != EXPANSIONS or
            any(event.get("thread") != entry["thread"] or
                event.get("mode_before") != 1 or
                event.get("mode_after") not in (0, 1) or
                event.get("display_counter") != 22 + (event["step"] + 1) // 1000
                for event in expansions)):
        raise ValueError("Late Case-1 completion/expansion chronology")
    return {"case0_success": case0, "case1_entry": entry,
            "case0_success_display_counter": 20,
            "case1_entry_display_counter": 22,
            "pairs": pairs, "display_expansions": expansions,
            "case0_completed_steps": 20000,
            "selected_bulk_sections": BULK_SECTIONS,
            "scope": "Same-run Case-1 10k..18k drift bracket, full node state and selected bulk cells"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=7200)
    args = parser.parse_args()
    print(capture_bounded(args.pid, args.tgm, args.out, timeout=args.timeout,
                          counters=COUNTERS, validator=validate_capture))


if __name__ == "__main__":
    main()
