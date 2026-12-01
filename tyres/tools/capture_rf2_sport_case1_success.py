"""Capture the matched Sport225 Case-1 48k success in one native invocation.

Arm a virgin idle one-point tTool process. The operator starts Run Automated;
this recorder only observes and detaches at the exact Case-1 success return.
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


def validate_capture(out: Path, before: dict) -> dict:
    packets = {}
    for kind in ("case0_success", "case1_entry", "case1_success"):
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
    if (completion.get("steps_seen") != 48000 or
            completion.get("getter_count") != len(calls) or
            completion.get("success_display") != ms["display_counter"]):
        raise ValueError("Completion packet")
    states = rs[0x2d0:BASE_BYTES]
    active = tuple(struct.unpack_from("<3d", states, i * 0xb0)
                   for i in range(NODES * 2))
    metric = completion_metric(active, total_mass=before["total_mass"],
                               full_state_count=STATE_COUNT,
                               section_count=122, axisymmetric=True)
    if not metric.complete:
        raise ValueError("Case-1 return signalled success without force convergence")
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
            "same_invocation": True}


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
        raise ValueError("Case-1 success hook template changed")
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
    bridge = Path(__file__).with_name("capture_rf2_sport_case1_success_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observation = validate_capture(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Executable/TGM changed during Case-1 success capture")
    save_json(out / "observation.json", observation)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "case1_success_sha256": observation["case1_success_sha256"]})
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
