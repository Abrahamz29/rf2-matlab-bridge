"""Bounded Sport225 Case-1 first display-boundary getter force recorder.

Arm on a fresh idle one-point tTool process. The caller starts one automated
run; this script never starts or controls the GUI. It detaches before local
Case-1 integration 1002, after the scheduled state at counter 1000. The
bounded 1000-step window brackets both integration and UI getter calls to the
axisymmetric force assembler.
"""
from __future__ import annotations

import argparse
import hashlib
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
from capture_rf2_sport_case0_force_phases import PROLOGUES
from capture_rf2_sport_case1_entry import decode_case0_success, decode_entry
from tyres.reconstruction.qsa_convergence import completion_metric

COUNTERS = (998, 999, 1000)
FORCE_BOUNDARY_FIRST = 997
FORCE_BOUNDARY_LAST = 1001
FORCE_BOUNDARY_MAX = 16
FORCE_VECTOR_COUNT = NODES * 2 * 3
FORCE_BRACKET_BYTES = FORCE_VECTOR_COUNT * 24 * 2
STATE_COUNT = NODES * 2 * 122
STATE_BYTES = STATE_COUNT * 0xB0
STATE_OFFSET = 0x2D0
PACKET_BYTES = STATE_OFFSET + STATE_BYTES
VECTOR_FIELDS = {"stored_force": 0, "velocity": 0x18,
                 "position": 0x30, "previous_force": 0x98}


def _vector_sha(raw: bytes, field: int) -> str:
    h = hashlib.sha256()
    for i in range(STATE_COUNT):
        start = STATE_OFFSET + i * 0xB0 + field
        h.update(raw[start:start + 24])
    return h.hexdigest()


def _max_vector_norm(raw: bytes, field: int, count: int) -> dict:
    best = (-1.0, -1)
    for i in range(count):
        v = struct.unpack_from("<3d", raw, STATE_OFFSET + i * 0xB0 + field)
        if not all(math.isfinite(x) for x in v):
            raise ValueError("Nonfinite Case-1 state vector")
        norm = math.sqrt(sum(x * x for x in v))
        if norm > best[0]:
            best = (norm, i)
    return {"norm": best[0], "state_index": best[1]}


def decode_earlystep(meta: dict, raw: bytes, before: dict,
                     counter: int, phase: str) -> dict:
    name = f"counter{counter}_{phase}"
    if (meta.get("kind") != "case1_first_display" or meta.get("phase") != phase or
            meta.get("counter") != counter or meta.get("step") != counter or
            meta.get("test_id") != 1 or meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            type(meta.get("thread")) is not int or len(raw) != PACKET_BYTES or
            meta.get("total_bytes") != PACKET_BYTES or
            meta.get("sha256") != digest(raw)):
        raise ValueError(f"{name} packet identity/hash")
    expected = (("qsa_header", 0, 0x2A0),
                ("scheduler_globals", 0x2A0, 0x30),
                ("states", STATE_OFFSET, STATE_BYTES))
    ranges = meta.get("ranges")
    if (not isinstance(ranges, list) or len(ranges) != 3 or
            tuple((r.get("label"), r.get("offset"), r.get("size"))
                  for r in ranges) != expected or
            int(ranges[0]["address"], 16) != int(before["qsa"], 16) or
            int(ranges[1]["address"], 16) !=
            int(before["loaded_image_base"], 16) + 0x4D1BFB0 or
            int(ranges[2]["address"], 16) != int(meta["state_begin"], 16)):
        raise ValueError(f"{name} range identity")
    header = raw[:0x2A0]
    state_begin, state_end = struct.unpack_from("<QQ", header, 0x150)
    profile_begin, profile_end = struct.unpack_from("<QQ", header, 0x100)
    if (header[0] != 1 or header[0x40] != 1 or
            struct.unpack_from("<I", header, 4)[0] != counter or
            struct.unpack_from("<I", header, 0x258)[0] != 1 or
            struct.unpack_from("<II", header, 0x118) != (2, 122) or
            struct.unpack_from("<d", header, 0x48)[0] != AXES["GaugePressure"] + 101325. or
            struct.unpack_from("<d", header, 0x60)[0] != AXES["CarcassTemperature"] or
            struct.unpack_from("<d", header, 0x68)[0] != 0. or
            state_begin != int(meta["state_begin"], 16) or
            state_end - state_begin != STATE_BYTES or
            profile_begin != int(meta["profile_begin"], 16) or
            profile_end - profile_begin != NODES * 0x2D0):
        raise ValueError(f"{name} structural condition/allocation")
    globals_ = raw[0x2A0:STATE_OFFSET]
    means = struct.unpack_from("<3d", globals_)
    if not all(math.isfinite(x) for x in means):
        raise ValueError(f"{name} scheduler means")
    active_forces = tuple(struct.unpack_from("<3d", raw, STATE_OFFSET + i * 0xB0)
                          for i in range(NODES * 2))
    metric = completion_metric(active_forces, total_mass=before["total_mass"],
                               full_state_count=STATE_COUNT, section_count=122,
                               axisymmetric=True)
    getter_calls = meta.get("ui_getter_calls")
    if (not isinstance(getter_calls, list) or
            len(getter_calls) != meta.get("ui_getter_count") or
            any(type(call.get("index")) is not int or
                call["index"] != i or call.get("test_id") not in (0, 1) or
                type(call.get("step")) is not int or
                call.get("thread") != meta["thread"]
                for i, call in enumerate(getter_calls))):
        raise ValueError(f"{name} getter chronology")
    return {"phase": phase, "counter": counter, "thread": meta["thread"],
            "state_begin": meta["state_begin"],
            "profile_begin": meta["profile_begin"],
            "packet_sha256": digest(raw),
            "states_sha256": digest(raw[STATE_OFFSET:]),
            "vectors_sha256": {label: _vector_sha(raw, offset)
                               for label, offset in VECTOR_FIELDS.items()},
            "max_speed_all_m_per_s": _max_vector_norm(raw, 0x18, STATE_COUNT),
            "max_speed_active_m_per_s": _max_vector_norm(raw, 0x18, NODES * 2),
            "max_stored_force_all_n": _max_vector_norm(raw, 0, STATE_COUNT),
            "max_stored_force_active_n": _max_vector_norm(raw, 0, NODES * 2),
            "computed_convergence": {"error_n": metric.combined_error,
                                     "threshold_n": metric.threshold,
                                     "progress_percent": metric.progress_percent,
                                     "complete": metric.complete},
            "ramp": struct.unpack_from("<d", header, 0x18)[0],
            "damping": struct.unpack_from("<d", header, 0x28)[0],
            "ui_getter_count": meta.get("ui_getter_count"),
            "ui_getter_calls": getter_calls,
            "scheduler": {"previous_mean": means[0],
                          "previous_previous_mean": means[1],
                          "reference_mean": means[2],
                          "counter": struct.unpack_from("<I", globals_, 0x18)[0],
                          "stagnant_samples": struct.unpack_from("<I", globals_, 0x20)[0]}}


def scheduler_transition(exit_raw: bytes, scheduled_raw: bytes, counter: int,
                         exit_getters: int, scheduled_getters: int) -> dict:
    """Report state-byte changes without assuming a scheduler mechanism."""
    if len(exit_raw) != PACKET_BYTES or len(scheduled_raw) != PACKET_BYTES:
        raise ValueError("Scheduler transition packet size")
    if counter not in COUNTERS or type(exit_getters) is not int or type(scheduled_getters) is not int:
        raise ValueError("Scheduler transition identity")
    getter_delta = scheduled_getters - exit_getters
    if getter_delta < 0:
        raise ValueError("Display getter count went backwards")
    changed = []
    fields = {"stored_force": (0, 0x18), "velocity": (0x18, 0x30),
              "position": (0x30, 0x48), "other": (0x48, 0x98),
              "previous_force": (0x98, 0xB0)}
    counts = {name: 0 for name in fields}
    for i in range(STATE_COUNT):
        start = STATE_OFFSET + i * 0xB0
        before = exit_raw[start:start + 0xB0]
        after = scheduled_raw[start:start + 0xB0]
        if before == after:
            continue
        changed.append(i)
        for name, (lo, hi) in fields.items():
            counts[name] += before[lo:hi] != after[lo:hi]
    return {"changed_state_count": len(changed),
            "changed_state_ranges": [
                [lo, hi] for lo, hi in _index_ranges(changed)],
            "changed_state_fields": counts,
            "display_getter_delta": getter_delta}


def _index_ranges(indices: list[int]):
    ranges = []
    for i in indices:
        if not ranges or i != ranges[-1][1] + 1:
            ranges.append([i, i])
        else:
            ranges[-1][1] = i
    return ranges


def decode_force_boundary(meta: dict, raw: bytes, before: dict, index: int,
                          thread: int) -> dict:
    if (meta.get("kind") != "case1_force_boundary" or
            meta.get("event_index") != index or
            meta.get("test_id") != 1 or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            meta.get("thread") != thread or
            type(meta.get("step")) is not int or
            not FORCE_BOUNDARY_FIRST <= meta["step"] <= FORCE_BOUNDARY_LAST or
            type(meta.get("refresh")) is not int or
            type(meta.get("return_rva")) is not str or
            type(meta.get("in_integration")) is not bool or
            type(meta.get("in_getter")) is not bool or
            meta["in_getter"] == meta["in_integration"] or
            (type(meta.get("getter_index")) is not int if meta["in_getter"]
             else meta.get("getter_index") is not None) or
            (meta["in_getter"] and meta["step"] != 999) or
            type(meta.get("ui_getter_count")) is not int or
            len(raw) != FORCE_BRACKET_BYTES or
            meta.get("total_bytes") != FORCE_BRACKET_BYTES or
            meta.get("sha256") != digest(raw)):
        raise ValueError(f"Force-boundary event {index} identity/hash")
    half = FORCE_BRACKET_BYTES // 2
    changed = []
    max_difference = 0.0
    for i in range(FORCE_VECTOR_COUNT):
        a = raw[i * 24:(i + 1) * 24]
        b = raw[half + i * 24:half + (i + 1) * 24]
        if a != b:
            changed.append(i)
            av, bv = struct.unpack("<3d", a), struct.unpack("<3d", b)
            if not all(math.isfinite(x) for x in (*av, *bv)):
                raise ValueError(f"Force-boundary event {index} nonfinite")
            max_difference = max(max_difference,
                                 *(abs(x - y) for x, y in zip(av, bv)))
    return {"event_index": index, "step": meta["step"],
            "thread": thread, "return_rva": meta["return_rva"],
            "refresh": meta["refresh"],
            "in_integration": meta["in_integration"],
            "in_getter": meta["in_getter"],
            "getter_index": meta["getter_index"],
            "ui_getter_count": meta["ui_getter_count"],
            "packet_sha256": digest(raw),
            "changed_force_vector_count": len(changed),
            "changed_force_vector_ranges": _index_ranges(changed),
            "max_abs_force_component_n": max_difference}


def validate_capture(folder: Path, before: dict) -> dict:
    success_meta = json.loads((folder / "case0-success.json").read_text(encoding="utf-8"))
    entry_meta = json.loads((folder / "case1-entry-ranges.json").read_text(encoding="utf-8"))
    completion = json.loads((folder / "completion.json").read_text(encoding="utf-8"))
    case0 = decode_case0_success(success_meta,
                                 (folder / "case0-success.bin").read_bytes(), before)
    entry_raw = (folder / "case1-entry.bin").read_bytes()
    entry = decode_entry(entry_meta, entry_raw, before)
    base = case0["completed_steps"]
    if (entry["scheduler"]["counter"] != base or
            case0["thread"] != entry["thread"] or
            case0["state_begin"] != entry["state_begin"] or
            case0["profile_begin"] != entry["profile_begin"]):
        raise ValueError("Case-0/Case-1 anchor chronology")
    pairs = []
    for counter in COUNTERS:
        rows = []
        raw_rows = []
        for phase in ("exit", "scheduled"):
            stem = f"counter{counter}_{phase}"
            meta = json.loads((folder / f"{stem}-ranges.json").read_text(encoding="utf-8"))
            raw = (folder / f"{stem}.bin").read_bytes()
            row = decode_earlystep(meta, raw, before, counter, phase)
            if (row["thread"] != entry["thread"] or
                    row["state_begin"] != entry["state_begin"] or
                    row["profile_begin"] != entry["profile_begin"] or
                    row["scheduler"]["counter"] != base + counter + (phase == "scheduled") or
                    type(row["ui_getter_count"]) is not int):
                raise ValueError(f"{stem} run/scheduler chronology")
            rows.append(row)
            raw_rows.append(raw)
        transition = scheduler_transition(raw_rows[0], raw_rows[1], counter,
                                          rows[0]["ui_getter_count"],
                                          rows[1]["ui_getter_count"])
        pairs.append({"counter": counter, "local_completed_steps": counter + 1,
                      "phases": rows, "scheduler_transition": transition})
    if (completion.get("kind") != "complete" or completion.get("test_id") != 1 or
            completion.get("qsa") != before["qsa"] or
            completion.get("thread") != entry["thread"] or
            completion.get("steps_seen") != COUNTERS[-1] + 1 or
            completion.get("force_call_count") != entry["force_call_count"] or
            completion.get("getter_count") != pairs[-1]["phases"][-1]["ui_getter_count"] or
            type(completion.get("force_boundary_count")) is not int or
            not 0 <= completion["force_boundary_count"] <= FORCE_BOUNDARY_MAX or
            completion.get("getter_force_count") != 2 or
            tuple(completion.get("counters", ())) != COUNTERS):
        raise ValueError("Case-1 completion chronology")
    force_boundary_events = []
    for index in range(completion["force_boundary_count"]):
        stem = f"force-{index:03d}"
        meta = json.loads((folder / f"{stem}.json").read_text(encoding="utf-8"))
        raw = (folder / f"{stem}.bin").read_bytes()
        force_boundary_events.append(
            decode_force_boundary(meta, raw, before, index, entry["thread"]))
    if any(a["step"] > b["step"] for a, b in
           zip(force_boundary_events, force_boundary_events[1:])):
        raise ValueError("Force-boundary event order")
    boundary_pair = pairs[1]
    exit_count = boundary_pair["phases"][0]["ui_getter_count"]
    scheduled_calls = boundary_pair["phases"][1]["ui_getter_calls"]
    getter_indices = {c["index"] for c in scheduled_calls[exit_count:]
                      if c["test_id"] == 1 and c["step"] == 999}
    observed_getter_indices = [item["getter_index"] for item in
                               force_boundary_events if item["in_getter"]]
    if (len(getter_indices) != 2 or len(observed_getter_indices) != 2 or
            set(observed_getter_indices) != getter_indices or
            len(set(observed_getter_indices)) != 2):
        raise ValueError("Force-boundary getter identity")
    return {"case0_success": case0, "case1_entry": entry,
            "pairs": pairs, "force_boundary_events": force_boundary_events,
            "case0_completed_steps": base,
            "scope": "Same-invocation Case-1 first display boundary and axisymmetric force calls nested in the UI getter; recorder adds no force recompute or GUI control"}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200 or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Fresh output, bounded timeout and exact one-point TGM required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Installed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if (template.count("const cfg=CONFIG") != 1 or
            template.count("Interceptor.attach(base.add(0x99f260)") != 1 or
            template.count("Interceptor.attach(base.add(0x9a3cd0)") != 1 or
            template.count("Interceptor.attach(base.add(0x7e7a50)") != 1 or
            template.count("Interceptor.attach(base.add(0xb7280)") != 1):
        raise ValueError("Case-1 first-display hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": 2, "sections": 122,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "axis_force_prologue": PROLOGUES["axis_force"],
           "counters": COUNTERS}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout, "counters": COUNTERS}
    bridge = Path(__file__).with_name("capture_rf2_sport_case1_first_display_getter_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observed = validate_capture(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during Case-1 early-step capture")
    save_json(out / "observation.json", observed)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact), "counters": COUNTERS,
              "phase_sha256": {f"counter{pair['counter']}_{phase['phase']}":
                               phase["packet_sha256"] for pair in observed["pairs"]
                               for phase in pair["phases"]},
              "force_boundary_sha256": {f"force-{item['event_index']:03d}":
                                        item["packet_sha256"] for item in
                                        observed["force_boundary_events"]}})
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
