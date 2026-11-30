"""Read-only first Sport225 structural Case-1 integration-entry recorder.

Arm against a fresh idle one-point tTool instance, then start one automated
run. It waits for successful Case 0, counts bounded pre-step axis force calls,
and stops before the first Case-1 integration mutates node state.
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
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, digest, save_json
from capture_rf2_qsa_snapshot import capture
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record
from capture_rf2_sport_patch_rotation_refresh import validate_bulk_idle
from capture_rf2_sport_case0_force_phases import PROLOGUES
from tyres.reconstruction.qsa_convergence import completion_metric

STATE_COUNT = NODES * 2 * 122
STATE_BYTES = STATE_COUNT * 0xB0
PACKET_BYTES = 0x2D0 + STATE_BYTES


def _getter_calls(meta: dict) -> list[dict]:
    calls = meta.get("ui_getter_calls")
    if (not isinstance(calls, list) or len(calls) > 128 or
            any(not isinstance(item, dict) or item.get("index") != i or
                item.get("test_id") not in (0, 1) or
                type(item.get("step")) is not int or
                type(item.get("thread")) is not int
                for i, item in enumerate(calls))):
        raise ValueError("Case-0/Case-1 UI getter chronology")
    return calls


def decode_case0_success(meta: dict, raw: bytes, before: dict) -> dict:
    step = meta.get("step")
    if (meta.get("kind") != "case0_success" or meta.get("test_id") != 0 or
            type(step) is not int or not 999 <= step <= 99999 or
            (step + 1) % 1000 or type(meta.get("thread")) is not int or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            len(raw) != PACKET_BYTES or meta.get("total_bytes") != PACKET_BYTES or
            meta.get("sha256") != digest(raw)):
        raise ValueError("Case-0 success packet identity/hash")
    ranges = meta.get("ranges")
    expected = (("qsa_header", 0, 0x2a0),
                ("scheduler_globals", 0x2a0, 0x30),
                ("states", 0x2d0, STATE_BYTES))
    if (not isinstance(ranges, list) or len(ranges) != 3 or
            tuple((r.get("label"), r.get("offset"), r.get("size"))
                  for r in ranges) != expected or
            int(ranges[0]["address"], 16) != int(before["qsa"], 16) or
            int(ranges[1]["address"], 16) !=
            int(before["loaded_image_base"], 16) + 0x4d1bfb0):
        raise ValueError("Case-0 success range layout")
    header = raw[:0x2a0]
    state_begin, state_end = struct.unpack_from("<QQ", header, 0x150)
    profile_begin, profile_end = struct.unpack_from("<QQ", header, 0x100)
    if (header[0] != 1 or header[0x40] != 1 or
            struct.unpack_from("<I", header, 4)[0] != step or
            struct.unpack_from("<I", header, 0x258)[0] != 0 or
            struct.unpack_from("<II", header, 0x118) != (2, 122) or
            struct.unpack_from("<d", header, 0x48)[0] != AXES["GaugePressure"] + 101325. or
            struct.unpack_from("<d", header, 0x60)[0] != AXES["CarcassTemperature"] or
            struct.unpack_from("<d", header, 0x68)[0] != 0. or
            state_begin != int(meta["state_begin"], 16) or
            state_begin != int(ranges[2]["address"], 16) or
            state_end - state_begin != STATE_BYTES or
            profile_begin != int(meta["profile_begin"], 16) or
            profile_end - profile_begin != NODES * 0x2d0):
        raise ValueError("Case-0 success structural condition")
    globals_ = raw[0x2a0:0x2d0]
    means = struct.unpack_from("<3d", globals_)
    counter = struct.unpack_from("<I", globals_, 0x18)[0]
    stagnant = struct.unpack_from("<I", globals_, 0x20)[0]
    saved = meta.get("scheduler", {})
    if (not all(math.isfinite(x) for x in means) or counter != step + 1 or
            saved.get("counter") != counter or
            saved.get("stagnant") != stagnant or
            tuple(saved.get(key) for key in
                  ("previous_mean", "previous_previous_mean", "reference_mean")) != means):
        raise ValueError("Case-0 success scheduler")
    states = raw[0x2d0:]
    active_forces = tuple(struct.unpack_from("<3d", states, i * 0xb0)
                          for i in range(NODES * 2))
    metric = completion_metric(active_forces, total_mass=before["total_mass"],
                               full_state_count=STATE_COUNT, section_count=122,
                               axisymmetric=True)
    getters = _getter_calls(meta)
    return {"step": step, "completed_steps": counter, "thread": meta["thread"],
            "state_begin": meta["state_begin"],
            "profile_begin": meta["profile_begin"],
            "packet_sha256": digest(raw), "states_sha256": digest(states),
            "scheduler": saved, "ui_getter_calls": getters,
            "computed_convergence": {"error_n": metric.combined_error,
                                     "threshold_n": metric.threshold,
                                     "progress_percent": metric.progress_percent,
                                     "complete": metric.complete}}


def decode_entry(meta: dict, raw: bytes, before: dict) -> dict:
    if (meta.get("kind") != "case1_entry" or meta.get("test_id") != 1 or
            meta.get("step") != 0xffffffff or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            type(meta.get("thread")) is not int or len(raw) != PACKET_BYTES or
            meta.get("total_bytes") != PACKET_BYTES or
            meta.get("sha256") != digest(raw)):
        raise ValueError("Case-1 entry packet identity/hash")
    ranges = meta.get("ranges")
    if (not isinstance(ranges, list) or len(ranges) != 3 or
            tuple((r.get("label"), r.get("offset"), r.get("size")) for r in ranges) !=
            (("qsa_header", 0, 0x2a0), ("scheduler_globals", 0x2a0, 0x30),
             ("states", 0x2d0, STATE_BYTES))):
        raise ValueError("Case-1 entry range layout")
    qsa = int(before["qsa"], 16)
    base = int(before["loaded_image_base"], 16)
    header = raw[:0x2a0]
    if (int(ranges[0]["address"], 16) != qsa or
            int(ranges[1]["address"], 16) != base + 0x4d1bfb0 or
            header[0] != 1 or header[0x40] != 1 or
            struct.unpack_from("<I", header, 4)[0] != 0xffffffff or
            struct.unpack_from("<II", header, 0x118) != (2, 122) or
            struct.unpack_from("<I", header, 0x258)[0] != 1 or
            struct.unpack_from("<d", header, 0x48)[0] != AXES["GaugePressure"] + 101325. or
            struct.unpack_from("<d", header, 0x60)[0] != AXES["CarcassTemperature"] or
            struct.unpack_from("<d", header, 0x68)[0] != 0. or
            struct.unpack_from("<3d", header, 0xc8) != (before["total_mass"] * 40., 0., 0.) or
            struct.unpack_from("<3d", header, 0xe0) != (0., 0., 0.)):
        raise ValueError("Case-1 entry structural condition")
    state_begin, state_end = struct.unpack_from("<QQ", header, 0x150)
    profile_begin, profile_end = struct.unpack_from("<QQ", header, 0x100)
    if (state_begin != int(meta["state_begin"], 16) or
            state_begin != int(ranges[2]["address"], 16) or
            state_end - state_begin != STATE_BYTES or
            profile_begin != int(meta["profile_begin"], 16) or
            profile_end - profile_begin != NODES * 0x2d0):
        raise ValueError("Case-1 entry allocation")
    globals_ = raw[0x2a0:0x2d0]
    previous = struct.unpack_from("<3d", globals_)
    counter = struct.unpack_from("<I", globals_, 0x18)[0]
    if (not all(math.isfinite(x) for x in previous) or
            not 1000 <= counter <= 100000 or counter % 1000 != 0):
        raise ValueError("Case-1 entry global scheduler")
    calls = meta.get("force_calls")
    if not isinstance(calls, list) or len(calls) > 8:
        raise ValueError("Case-1 pre-step force-call count")
    for index, call in enumerate(calls):
        if (call.get("index") != index or type(call.get("thread")) is not int or
                call.get("refresh") != 0 or
                call.get("pressure") != AXES["GaugePressure"] + 101325. or
                not 0 <= int(call["return_rva"], 16) < 0x2000000):
            raise ValueError("Case-1 pre-step force-call metadata")
    getters = _getter_calls(meta)
    return {"force_call_count": len(calls), "force_calls": calls,
            "ui_getter_calls": getters,
            "thread": meta["thread"], "state_begin": meta["state_begin"],
            "profile_begin": meta["profile_begin"],
            "states_sha256": digest(raw[0x2d0:]),
            "packet_sha256": digest(raw),
            "ramp": struct.unpack_from("<d", header, 0x18)[0],
            "damping": struct.unpack_from("<d", header, 0x28)[0],
            "scheduler": {"previous_mean": previous[0],
                          "previous_previous_mean": previous[1],
                          "reference_mean": previous[2],
                          "counter": counter,
                          "stagnant_samples": struct.unpack_from("<I", globals_, 0x20)[0]}}


def validate_capture(folder: Path, before: dict) -> dict:
    success = json.loads((folder / "case0-success.json").read_text(encoding="utf-8"))
    meta = json.loads((folder / "case1-entry-ranges.json").read_text(encoding="utf-8"))
    raw = (folder / "case1-entry.bin").read_bytes()
    completion = json.loads((folder / "completion.json").read_text(encoding="utf-8"))
    row = decode_entry(meta, raw, before)
    case0 = decode_case0_success(success, (folder / "case0-success.bin").read_bytes(), before)
    if (success.get("kind") != "case0_success" or success.get("test_id") != 0 or
            success.get("qsa") != before["qsa"] or
            success.get("controller") != before["controller"] or
            type(success.get("step")) is not int or
            success["step"] + 1 != row["scheduler"]["counter"] or
            success.get("thread") != row["thread"] or
            success.get("scheduler", {}).get("counter") != row["scheduler"]["counter"] or
            case0["state_begin"] != row["state_begin"] or
            case0["profile_begin"] != row["profile_begin"] or
            row["ui_getter_calls"][:len(case0["ui_getter_calls"])] !=
            case0["ui_getter_calls"] or
            completion.get("kind") != "complete" or
            completion.get("test_id") != 1 or
            completion.get("thread") != row["thread"] or
            completion.get("qsa") != before["qsa"] or
            completion.get("force_call_count") != row["force_call_count"]):
        raise ValueError("Case-0/Case-1 entry chronology")
    return {"case0_success": case0, "case1_entry": row,
            "scope": "First Case-1 integration entry after same-invocation Case-0 success"}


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
    if template.count("const cfg=CONFIG") != 1 or template.count("0xb7280") != 2:
        raise ValueError("Case-1 entry hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": 2, "sections": 122,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "axis_force_prologue": PROLOGUES["axis_force"]}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    bridge = Path(__file__).with_name("capture_rf2_sport_case1_entry_bridge.mjs")
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout}
    subprocess.run(["node", str(bridge)], input=json.dumps(request),
                   text=True, check=True)
    observed = validate_capture(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during Case-1 entry capture")
    save_json(out / "observation.json", observed)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "case0_success_sha256": observed["case0_success"]["packet_sha256"],
              "case0_completed_steps": observed["case0_success"]["completed_steps"],
              "entry_sha256": observed["case1_entry"]["packet_sha256"],
              "force_call_count": observed["case1_entry"]["force_call_count"]})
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
