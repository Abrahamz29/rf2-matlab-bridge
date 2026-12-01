"""Capture the optional initial UI getter chain and first Sport225 Case-0 step.

Arm on a fresh idle one-point tTool instance. This recorder only reads memory;
the caller starts and stops the automated run in the UI after ARMED.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, digest, save_json
from capture_rf2_qsa_snapshot import capture
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record
from capture_rf2_sport_patch_rotation_refresh import validate_bulk_idle
from capture_rf2_sport_case0_force_bracket import PROLOGUES

LAYERS, SECTIONS, CELL_SIZE = 2, 122, 0xBF8
STATE_COUNT = NODES * LAYERS * SECTIONS
STATE_BYTES = STATE_COUNT * 0xB0
SELECTED_SECTIONS = (0, 1, SECTIONS - 1)
CELLS_PER_SECTION = NODES - 1
BULK_BYTES = len(SELECTED_SECTIONS) * CELLS_PER_SECTION * CELL_SIZE
STATE_OFFSET = 0x2D0
BULK_OFFSET = STATE_OFFSET + STATE_BYTES
PACKET_BYTES = BULK_OFFSET + BULK_BYTES


def phase_pattern(getter_count: int, setup_index: int = 0) -> list[str]:
    if getter_count not in (0, 2):
        raise ValueError("Expected zero or two pre-step UI getters")
    if not 0 <= setup_index <= getter_count:
        raise ValueError("Setup boundary among initial getters required")
    names = []
    for i in range(getter_count):
        if i == setup_index:
            names.append("setup_exit")
        names.extend(("getter_before", "force_before", "force_after", "getter_after"))
    if setup_index == getter_count:
        names.append("setup_exit")
    return names + ["step_before", "step_after"]


def _read_phase(folder: Path, index: int, before: dict, expected: str,
                strict_condition: bool) -> tuple[dict, bytes]:
    stem = f"event-{index:03d}"
    meta = json.loads((folder / f"{stem}.json").read_text(encoding="utf-8"))
    raw = (folder / f"{stem}.bin").read_bytes()
    if (meta.get("kind") != "phase" or meta.get("phase") != expected or
            meta.get("index") != index or meta.get("test_id") != 0 or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            type(meta.get("thread")) is not int or
            meta.get("total_bytes") != PACKET_BYTES or len(raw) != PACKET_BYTES or
            meta.get("sha256") != digest(raw) or
            meta.get("selected_sections") != list(SELECTED_SECTIONS) or
            meta.get("cell_size") != CELL_SIZE or
            meta.get("cells_per_section") != CELLS_PER_SECTION):
        raise ValueError(f"Initial {stem} identity/hash")
    expected_ranges = (("qsa_header", 0, 0x2A0),
                       ("scheduler_globals", 0x2A0, 0x30),
                       ("states", STATE_OFFSET, STATE_BYTES),
                       ("selected_bulk", BULK_OFFSET, BULK_BYTES))
    ranges = meta.get("ranges")
    if (not isinstance(ranges, list) or len(ranges) != 4 or
            tuple((r.get("label"), r.get("offset"), r.get("size"))
                  for r in ranges) != expected_ranges):
        raise ValueError(f"Initial {stem} range layout")
    header = raw[:0x2A0]
    qsa = int(before["qsa"], 16)
    base = int(before["loaded_image_base"], 16)
    state_begin, state_end = struct.unpack_from("<QQ", header, 0x150)
    profile_begin, profile_end = struct.unpack_from("<QQ", header, 0x100)
    cells_begin, cells_end = struct.unpack_from("<QQ", header, 0x168)
    if (int(ranges[0]["address"], 16) != qsa or
            int(ranges[1]["address"], 16) != base + 0x4D1BFB0 or
            int(ranges[2]["address"], 16) != state_begin or
            int(ranges[3]["address"], 16) != cells_begin or
            meta.get("state_begin") != hex(state_begin) or
            meta.get("profile_begin") != hex(profile_begin) or
            meta.get("cells_begin") != hex(cells_begin) or
            state_end - state_begin != STATE_BYTES or
            profile_end - profile_begin != NODES * 0x2D0 or
            cells_end - cells_begin != SECTIONS * CELLS_PER_SECTION * CELL_SIZE or
            header[0] != 1 or header[0x40] not in (0, 1) or
            (expected != "setup_exit" and
             struct.unpack_from("<I", header, 0x258)[0] != 0) or
            struct.unpack_from("<II", header, 0x118) != (LAYERS, SECTIONS)):
        raise ValueError(f"Initial {stem} allocation/condition")
    pressure, temperature, rotation = (struct.unpack_from("<d", header, at)[0]
                                       for at in (0x48, 0x60, 0x68))
    if (not all(math.isfinite(v) for v in (pressure, temperature, rotation)) or
            strict_condition and (header[0x40] != 1 or
                                  pressure != AXES["GaugePressure"] + 101325. or
                                  temperature != AXES["CarcassTemperature"] or
                                  rotation != AXES["RotationSquared"])):
        raise ValueError(f"Initial {stem} axes")
    step = struct.unpack_from("<I", header, 4)[0]
    if step != meta.get("step") or step != (0 if expected == "step_after" else 0xFFFFFFFF):
        raise ValueError(f"Initial {stem} step counter")
    return meta, raw


def _changed_rows(left: bytes, right: bytes, offset: int, size: int) -> int:
    return sum(left[STATE_OFFSET + i * 0xB0 + offset:
                    STATE_OFFSET + i * 0xB0 + offset + size] !=
               right[STATE_OFFSET + i * 0xB0 + offset:
                     STATE_OFFSET + i * 0xB0 + offset + size]
               for i in range(STATE_COUNT))


def validate_capture(folder: Path, before: dict) -> dict:
    finish = json.loads((folder / "completion.json").read_text(encoding="utf-8"))
    count = finish.get("getter_count")
    event_count = finish.get("event_count")
    actual = [json.loads((folder / f"event-{i:03d}.json").read_text(encoding="utf-8"))["phase"]
              for i in range(event_count)] if type(event_count) is int and 0 <= event_count <= 12 else []
    matching = [(i, phase_pattern(count, i)) for i in range(count + 1)
                if actual == phase_pattern(count, i)] if count in (0, 2) else []
    if len(matching) != 1:
        raise ValueError("Initial setup/getter phase order")
    setup_index, pattern = matching[0]
    if (finish.get("kind") != "complete" or finish.get("test_id") != 0 or
            finish.get("qsa") != before["qsa"] or
            finish.get("force_count") != count or
            event_count != len(pattern) or
            not isinstance(finish.get("call_log"), list) or
            len(finish["call_log"]) != count * 2):
        raise ValueError("Initial completion/phase count")
    for i in range(count):
        metric, force = finish["call_log"][2 * i:2 * i + 2]
        if (metric.get("kind") != "metric" or force.get("kind") != "force" or
                metric.get("getter_index") != i or force.get("getter_index") != i or
                metric.get("step") != 0xFFFFFFFF or force.get("step") != 0xFFFFFFFF or
                force.get("refresh") != 0 or force.get("return_rva") != "0x9a4522"):
            raise ValueError("Initial getter metric/force call path")
    setup_event = 4 * setup_index
    events = [_read_phase(folder, i, before, name, i > setup_event)
              for i, name in enumerate(pattern)]
    if (finish["thread"] != events[-1][0]["thread"] or
            events[-2][0]["thread"] != events[-1][0]["thread"] or
            any(m["getter_count"] > count or m["force_count"] > count
                for m, _ in events)):
        raise ValueError("Initial packet count/step-thread continuity")
    post_setup = events[setup_event][0]
    if any((m["state_begin"], m["profile_begin"], m["cells_begin"]) !=
           (post_setup["state_begin"], post_setup["profile_begin"], post_setup["cells_begin"])
           for m, _ in events[setup_event:]):
        raise ValueError("Initial post-setup allocation continuity")
    for getter_index in range(count):
        start = 4 * getter_index + int(setup_index <= getter_index)
        allocation = tuple(events[start][0][key]
                           for key in ("state_begin", "profile_begin", "cells_begin"))
        for event_index in range(start, start + 4):
            if events[event_index][0]["getter_index"] != getter_index:
                raise ValueError("Initial getter packet index")
            if events[event_index][0]["thread"] != events[start][0]["thread"]:
                raise ValueError("Initial getter thread continuity")
            if tuple(events[event_index][0][key]
                     for key in ("state_begin", "profile_begin", "cells_begin")) != allocation:
                raise ValueError("Initial getter allocation continuity")
    if any(events[i][0]["getter_index"] is not None
           for i in (setup_event, len(events) - 2, len(events) - 1)):
        raise ValueError("Initial non-getter packet scope")
    chain = []
    for i, ((m1, a), (m2, b)) in enumerate(zip(events, events[1:])):
        chain.append({"from": m1["phase"], "to": m2["phase"],
                      "force_rows_changed": _changed_rows(a, b, 0, 24),
                      "velocity_rows_changed": _changed_rows(a, b, 0x18, 24),
                      "position_rows_changed": _changed_rows(a, b, 0x30, 24),
                      "contact_rows_changed": _changed_rows(a, b, 0x90, 8),
                      "bulk_bytes_changed": sum(x != y for x, y in
                                                zip(a[BULK_OFFSET:], b[BULK_OFFSET:]))})
    return {"case0_initial_getters": count, "setup_after_getters": setup_index,
            "setup_thread": events[setup_event][0]["thread"],
            "integration_thread": events[-1][0]["thread"],
            "getter_threads": [events[4 * i + int(setup_index <= i)][0]["thread"]
                               for i in range(count)],
            "phases": [{"phase": m["phase"], "getter_index": m["getter_index"],
                        "thread": m["thread"], "step": m["step"],
                        "native_case_index": struct.unpack_from("<I", raw, 0x258)[0],
                        "getter_count": m["getter_count"],
                        "force_count": m["force_count"],
                        "display_counter": m["display_counter"],
                        "packet_sha256": m["sha256"],
                        "selected_bulk_sha256": digest(raw[BULK_OFFSET:]),
                        "ramp": struct.unpack_from("<d", raw, 0x18)[0],
                        "damping": struct.unpack_from("<d", raw, 0x28)[0],
                        "scheduler_counter": struct.unpack_from("<I", raw, 0x2A0 + 0x18)[0]}
                       for m, raw in events],
            "transitions": chain,
            "call_log": finish["call_log"],
            "scope": "Same-run Case-0 setup, optional initial UI getter force calls and first integration; selected bulk sectors 0,1,last"}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 600) -> Path:
    if out.exists() or not 1 <= timeout <= 7200 or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Fresh output, timeout and exact Sport225 TGM required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Installed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    for marker in ("const cfg=CONFIG", "Interceptor.attach(base.add(0x9917e0)",
                   "Interceptor.attach(base.add(0x7e7a50)",
                   "Interceptor.attach(base.add(0x9a44c0)",
                   "Interceptor.attach(base.add(0xb7280)",
                   "Interceptor.attach(base.add(0x9a3cd0)"):
        if template.count(marker) != 1:
            raise ValueError("Initial hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": LAYERS, "sections": SECTIONS,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "axis_force_prologue": PROLOGUES["axis_force"]}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_sport_case0_initial_getters_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observed = validate_capture(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("EXE/TGM changed during initial capture")
    save_json(out / "observation.json", observed)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "phase_sha256": {f"event-{i:03d}": row["packet_sha256"]
                               for i, row in enumerate(observed["phases"])}})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()
    print(capture_probe(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
