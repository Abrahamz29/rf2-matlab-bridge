"""Capture Sport225 Case-2 setup/getters/first step after matched Cases 0–1.

Arm a virgin idle one-point tTool process. The operator starts Run Automated;
this recorder only observes and detaches before the second Case-2 integration.
"""
from __future__ import annotations

import argparse
import json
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

STATE_COUNT = NODES * 2 * 122
BASE_BYTES = 0x2d0 + STATE_COUNT * 0xb0
PROFILE_BYTES = NODES * 0x2d0
CONTROLLER_BYTES = 0x23b0
FULL_BYTES = BASE_BYTES + PROFILE_BYTES + CONTROLLER_BYTES
BULK_BYTES = 3 * (NODES - 1) * 0xbf8
CASE2_BYTES = FULL_BYTES + BULK_BYTES


def validate_capture(out: Path, before: dict) -> dict:
    packets = {}
    for kind in ("case0_success", "case1_entry", "case1_success",
                 "case2_setup_exit", "case2_first_step_enter",
                 "case2_first_step_exit", "case2_first_step_scheduled"):
        meta = json.loads((out / f"{kind}.json").read_text(encoding="utf-8"))
        raw = (out / f"{kind}.bin").read_bytes()
        if meta.get("sha256") != digest(raw):
            raise ValueError(f"{kind}: SHA mismatch")
        packets[kind] = (meta, raw)
    m0, r0 = packets["case0_success"]
    m1, r1 = packets["case1_entry"]
    ms, rs = packets["case1_success"]
    if (int(before["controller"], 16) + 0x16a8 != int(before["qsa"], 16) or
            any(m["qsa"] != before["qsa"] or
                m["controller"] != before["controller"]
                for m in (m0, m1, ms))):
        raise ValueError("QSA/controller address identity")
    d0 = decode_case0_success(m0, r0, before)
    d1 = decode_entry(m1, r1, before)
    if (d0["completed_steps"] != 20000 or m0["display_counter"] != 20 or
            m1["display_counter"] != 22 or
            m0["thread"] != m1["thread"] or m1["thread"] != ms["thread"] or
            m0["state_begin"] != m1["state_begin"] or
            m1["state_begin"] != ms["state_begin"] or
            m0["profile_begin"] != m1["profile_begin"] or
            m1["profile_begin"] != ms["profile_begin"]):
        raise ValueError("Same-process branch, display, thread or allocation mismatch")
    expected_ranges = (("qsa_header", 0, 0x2a0),
                       ("scheduler_globals", 0x2a0, 0x30),
                       ("states", 0x2d0, STATE_COUNT * 0xb0),
                       ("profile", BASE_BYTES, PROFILE_BYTES),
                       ("controller", BASE_BYTES + PROFILE_BYTES, CONTROLLER_BYTES))
    if (len(rs) != FULL_BYTES or ms.get("total_bytes") != FULL_BYTES or
            tuple((x["label"], x["offset"], x["size"]) for x in ms["ranges"]) !=
            expected_ranges or
            int(ms["ranges"][3]["address"], 16) != int(ms["profile_begin"], 16) or
            int(ms["ranges"][4]["address"], 16) != int(ms["controller"], 16)):
        raise ValueError("Case-1 full packet layout")
    header = rs[:0x2a0]
    if (header[0] != 1 or header[0x40] != 1 or
            struct.unpack_from("<I", header, 4)[0] != 47999 or
            struct.unpack_from("<I", header, 0x258)[0] != 1 or
            struct.unpack_from("<II", header, 0x118) != (2, 122) or
            struct.unpack_from("<d", header, 0x48)[0] != AXES["GaugePressure"] + 101325. or
            struct.unpack_from("<d", header, 0x60)[0] != AXES["CarcassTemperature"] or
            struct.unpack_from("<d", header, 0x68)[0] != AXES["RotationSquared"]):
        raise ValueError("Case-1 final structural header")
    ctl = rs[BASE_BYTES + PROFILE_BYTES:]
    if struct.unpack_from("<I", ctl, 0x169c)[0] != ms["display_counter"]:
        raise ValueError("Controller display counter")
    globals_ = rs[0x2a0:0x2d0]
    if (struct.unpack_from("<I", globals_, 0x18)[0] != 68000 or
            ms["scheduler"]["counter"] != 68000):
        raise ValueError("Case-1 success scheduler")
    calls = ms["ui_getter_calls"]
    if (ms["ui_getter_count"] != len(calls) or len(calls) > 256 or
            calls[:len(m1["ui_getter_calls"])] != m1["ui_getter_calls"] or
            any(c["index"] != i or c["thread"] != ms["thread"]
                for i, c in enumerate(calls))):
        raise ValueError("Getter chronology")
    completion = json.loads((out / "completion.json").read_text(encoding="utf-8"))
    if (completion.get("case0_steps") != 20000 or
            completion.get("case1_steps") != 48000 or
            completion.get("case1_entry_display") != 22 or
            completion.get("case1_success_display") != 69 or
            completion.get("case2_steps_seen") != 1):
        raise ValueError("Case-2 completion packet")
    states = rs[0x2d0:BASE_BYTES]
    active = tuple(struct.unpack_from("<3d", states, i * 0xb0)
                   for i in range(NODES * 2))
    metric = completion_metric(active, total_mass=before["total_mass"],
                               full_state_count=STATE_COUNT,
                               section_count=122, axisymmetric=True)
    if not metric.complete:
        raise ValueError("Case-1 return signalled success without force convergence")
    phase_names = ("case2_setup_exit", "case2_first_step_enter",
                   "case2_first_step_exit", "case2_first_step_scheduled")
    setup_calls = packets["case2_setup_exit"][0]["ui_getter_calls"]
    transition_calls = setup_calls[len(calls):]
    if (setup_calls[:len(calls)] != calls or len(transition_calls) != 2 or
            any(call != {"index": len(calls) + index, "test_id": 1,
                         "step": 47999, "thread": ms["thread"],
                         "display_counter": 70, "scheduler_counter": 68000}
                for index, call in enumerate(transition_calls)) or
            packets["case2_setup_exit"][0]["case2_getter_calls"] != []):
        raise ValueError("Post-Case-1 display70 getter transition")
    first = None
    case2_phases = []
    for index, kind in enumerate(phase_names):
        meta, raw = packets[kind]
        if (len(raw) != CASE2_BYTES or meta["total_bytes"] != CASE2_BYTES or
                meta["qsa"] != before["qsa"] or
                meta["controller"] != before["controller"] or
                meta["thread"] != ms["thread"] or
                meta["scheduler"]["counter"] != (68001 if index == 3 else 68000) or
                meta["display_counter"] != (70 if index == 0 else 71) or
                meta["selected_sections"] != [0, 1, 121] or
                meta["cell_size"] != 0xbf8 or
                meta["cells_per_section"] != NODES - 1 or
                len(meta["ranges"]) != 6 or
                tuple(r["label"] for r in meta["ranges"]) !=
                ("qsa_header", "scheduler_globals", "states", "profile",
                 "controller", "selected_bulk") or
                meta["ranges"][5]["offset"] != FULL_BYTES or
                meta["ranges"][5]["size"] != BULK_BYTES):
            raise ValueError(f"{kind}: packet identity/layout")
        if index == 0:
            first = (meta["state_begin"], meta["profile_begin"], meta["cells_begin"])
        elif first != (meta["state_begin"], meta["profile_begin"], meta["cells_begin"]):
            raise ValueError("Case-2 allocation changed within first step")
        header = raw[:0x2a0]
        if (header[0] != 1 or
                struct.unpack_from("<II", header, 0x118) != (2, 122) or
                (index > 0 and
                 (struct.unpack_from("<I", header, 0x258)[0] != 2 or
                  struct.unpack_from("<I", header, 4)[0] !=
                  (0xffffffff if index == 1 else 0)))):
            raise ValueError(f"{kind}: Case-2 header")
        if (meta["ui_getter_count"] != len(meta["ui_getter_calls"]) or
                meta["ui_getter_calls"][:len(setup_calls)] != setup_calls or
                meta["case2_getter_calls"] !=
                meta["ui_getter_calls"][len(setup_calls):]):
            raise ValueError(f"{kind}: getter chronology")
        case2_phases.append({"kind": kind, "packet_sha256": digest(raw),
                             "test_id": meta["test_id"], "step": meta["step"],
                             "display_counter": meta["display_counter"],
                             "getter_count": meta["ui_getter_count"],
                             "state_sha256": digest(raw[0x2d0:BASE_BYTES]),
                             "bulk_sha256": digest(raw[FULL_BYTES:])})
    for previous, current in zip(phase_names, phase_names[1:]):
        a = packets[previous][0]["ui_getter_calls"]
        b = packets[current][0]["ui_getter_calls"]
        if b[:len(a)] != a:
            raise ValueError("Getter chronology regressed")
    enter_calls = packets["case2_first_step_enter"][0]["case2_getter_calls"]
    if (completion.get("case2_getters_before_first_step") != enter_calls or
            completion.get("getter_count") !=
            packets["case2_first_step_scheduled"][0]["ui_getter_count"]):
        raise ValueError("Case-2 pre-step getters/completion mismatch")
    return {"case0_completed_steps": 20000, "case0_display_counter": 20,
            "case1_entry_display_counter": 22,
            "case1_completed_steps": 48000,
            "case1_success_display_counter": ms["display_counter"],
            "global_scheduler_counter": 68000,
            "getter_count": len(calls), "getter_calls": calls,
            "computed_convergence": {"error_n": metric.combined_error,
                                     "threshold_n": metric.threshold,
                                     "complete": metric.complete},
            "case0_success_sha256": digest(r0),
            "case1_entry_sha256": digest(r1),
            "case1_success_sha256": digest(rs),
            "state_sha256": digest(states),
            "profile_sha256": digest(rs[BASE_BYTES:BASE_BYTES+PROFILE_BYTES]),
            "controller_sha256": digest(ctl),
            "same_invocation": True,
            "post_case1_transition_getters": transition_calls,
            "case2_getters_before_first_step": enter_calls,
            "case2_phases": case2_phases}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200 or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Fresh output, bounded timeout, exact one-point TGM required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Installed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if (template.count("const cfg=CONFIG") != 1 or
            template.count("Interceptor.attach(base.add(0x99f260)") != 1 or
            template.count("Interceptor.attach(base.add(0x9a3cd0)") != 1):
        raise ValueError("Case-2 first-step hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": 2, "sections": 122,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "axis_force_prologue": PROLOGUES["axis_force"],
           "max_getters": 256}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout, "max_getters": 256}
    bridge = Path(__file__).with_name("capture_rf2_sport_case2_firststep_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observation = validate_capture(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Executable/TGM changed during Case-2 first-step capture")
    save_json(out / "observation.json", observation)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "case1_success_sha256": observation["case1_success_sha256"],
              "case2_phase_sha256": {row["kind"]: row["packet_sha256"]
                                     for row in observation["case2_phases"]}})
    return out


def finalize_existing_capture(out: Path, tgm: Path) -> Path:
    """Validate complete raw packets after an offline-validator-only failure.

    This performs no process attach and leaves the original raw packets intact.
    """
    if (not out.is_dir() or (out / "observation.json").exists() or
            (out / "manifest.json").exists()):
        raise ValueError("Expected raw-only existing capture directory")
    before = json.loads((out / "before.json").read_text(encoding="utf-8"))
    source = Path(before["source"])
    if (digest(source.read_bytes()) != EXE_SHA or
            digest(tgm.read_bytes()) != PROBE_SHA or
            before["source_sha256"] != EXE_SHA or
            before["tgm_sha256"] != PROBE_SHA):
        raise ValueError("Capture executable/TGM identity changed")
    compact = probe_record(tgm)
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": 2, "sections": 122,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "axis_force_prologue": PROLOGUES["axis_force"],
           "max_getters": 256}
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if template.count("const cfg=CONFIG") != 1:
        raise ValueError("Case-2 hook template changed")
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    observation = validate_capture(out, before)
    save_json(out / "observation.json", observation)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "case1_success_sha256": observation["case1_success_sha256"],
              "case2_phase_sha256": {row["kind"]: row["packet_sha256"]
                                     for row in observation["case2_phases"]},
              "post_capture_validation": True})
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
