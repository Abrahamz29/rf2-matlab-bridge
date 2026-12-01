"""Capture a matched Sport225 Case-1 scheduled state at local step 20,000.

Arm on a fresh idle tTool with the pinned one-point TGM loaded. The caller
starts Run Automated only after ARMED. This recorder never controls the GUI
and detaches before local Case-1 integration 20,001.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, digest, save_json
from capture_rf2_qsa_snapshot import capture
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record
from capture_rf2_sport_patch_rotation_refresh import validate_bulk_idle
from capture_rf2_sport_case0_force_phases import PROLOGUES
from capture_rf2_sport_case1_entry import decode_case0_success, decode_entry
from capture_rf2_sport_case1_intermediate import (
    decode_intermediate, scheduler_transition,
)

COUNTERS = (1999, 3999, 9999, 17999, 19998, 19999)
DISPLAY_BOUNDARIES = (1999, 9999, 17999)


def validate_capture(folder: Path, before: dict) -> dict:
    success_meta = json.loads((folder / "case0-success.json").read_text(encoding="utf-8"))
    entry_meta = json.loads((folder / "case1-entry-ranges.json").read_text(encoding="utf-8"))
    completion = json.loads((folder / "completion.json").read_text(encoding="utf-8"))
    case0 = decode_case0_success(success_meta,
                                 (folder / "case0-success.bin").read_bytes(), before)
    entry = decode_entry(entry_meta, (folder / "case1-entry.bin").read_bytes(), before)
    first_two = case0["ui_getter_calls"][:2]
    if (case0["completed_steps"] != 20000 or
            success_meta.get("display_counter") != 20 or
            entry_meta.get("display_counter") != 22 or
            len(case0["ui_getter_calls"]) != 40 or
            [(x["test_id"], x["step"]) for x in first_two] !=
            [(0, 0xffffffff), (0, 0xffffffff)] or
            entry["force_call_count"] != 0 or
            len(entry["ui_getter_calls"]) != 42 or
            entry["ui_getter_calls"][:40] != case0["ui_getter_calls"] or
            [(x["test_id"], x["step"]) for x in
             entry["ui_getter_calls"][40:]] != [(0, 19999), (0, 19999)] or
            entry["scheduler"]["counter"] != 20000 or
            case0["thread"] != entry["thread"] or
            case0["state_begin"] != entry["state_begin"] or
            case0["profile_begin"] != entry["profile_begin"]):
        raise ValueError("Unmatched Case-0/Case-1 counter-22 branch")
    pairs = []
    for counter in COUNTERS:
        rows, packets = [], []
        for phase in ("exit", "scheduled"):
            stem = f"counter{counter}_{phase}"
            meta = json.loads((folder / f"{stem}-ranges.json").read_text(encoding="utf-8"))
            raw = (folder / f"{stem}.bin").read_bytes()
            row = decode_intermediate(meta, raw, before, counter, phase)
            completed = counter + (phase == "scheduled")
            expected_getters = 42 + 2 * (completed // 1000)
            expected_display = 22 + completed // 1000
            calls = meta.get("ui_getter_calls")
            if (row["thread"] != entry["thread"] or
                    row["state_begin"] != entry["state_begin"] or
                    row["profile_begin"] != entry["profile_begin"] or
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
            packets[0], packets[1], counter,
            rows[0]["ui_getter_count"], rows[1]["ui_getter_count"],
            rows[0]["display_counter"], rows[1]["display_counter"],
            counters=COUNTERS, no_display_counter=19998,
        )
        pairs.append({"counter": counter, "local_completed_steps": counter + 1,
                      "phases": rows, "scheduler_transition": transition})
    expansions = completion.get("display_expansions")
    if (completion.get("kind") != "complete" or completion.get("test_id") != 1 or
            completion.get("qsa") != before["qsa"] or
            completion.get("thread") != entry["thread"] or
            completion.get("steps_seen") != 20000 or
            completion.get("getter_count") != 82 or
            completion.get("force_call_count") != 0 or
            tuple(completion.get("counters", ())) != COUNTERS or
            not isinstance(expansions, list) or
            tuple(event.get("step") for event in expansions) != DISPLAY_BOUNDARIES or
            any(event.get("thread") != entry["thread"] or
                event.get("mode_before") != 1 or
                event.get("mode_after") not in (0, 1) or
                event.get("display_counter") != 22 + (event["step"] + 1) // 1000
                for event in expansions)):
        raise ValueError("Case-1 20k completion/expansion chronology")
    return {"case0_success": case0, "case1_entry": entry,
            "case0_success_display_counter": 20,
            "case1_entry_display_counter": 22,
            "pairs": pairs, "display_expansions": expansions,
            "case0_completed_steps": 20000,
            "scope": "Same-run Case-1 20k scheduled state; matched counter-22 branch only"}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200,
                  counters: tuple[int, ...] = COUNTERS,
                  validator=validate_capture) -> Path:
    if out.exists() or not 1 <= timeout <= 7200 or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Fresh output, bounded timeout and exact one-point TGM required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Installed ModMode executable changed")
    template = Path(__file__).with_name("capture_rf2_sport_case1_intermediate.js").read_text(
        encoding="utf-8")
    if (template.count("const cfg=CONFIG") != 1 or
            template.count("Interceptor.attach(base.add(0x99f260)") != 1 or
            template.count("Interceptor.attach(base.add(0x9a3cd0)") != 1 or
            template.count("Interceptor.attach(base.add(0xb7280)") != 1):
        raise ValueError("Case-1 hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": 2, "sections": 122,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "axis_force_prologue": PROLOGUES["axis_force"],
           "counters": counters, "required_case0_steps": 20000,
           "required_entry_display_counter": 22}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout, "counters": counters}
    bridge = Path(__file__).with_name("capture_rf2_sport_case1_intermediate_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observed = validator(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during Case-1 20k capture")
    save_json(out / "observation.json", observed)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact), "counters": counters,
              "phase_sha256": {f"counter{pair['counter']}_{phase['phase']}":
                               phase["packet_sha256"] for pair in observed["pairs"]
                               for phase in pair["phases"]}})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=7200)
    args = parser.parse_args()
    print(capture_probe(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
