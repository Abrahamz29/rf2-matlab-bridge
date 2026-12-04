"""Read-only Sport225 Case-2 first-display and successful-return recorder.

Arm a virgin idle one-point tTool process, then start Run Automated. This
recorder rejects the wrong Case-0/1 branch and never controls the application.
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
from capture_rf2_sport_case2_firststep import (
    BASE_BYTES, FULL_BYTES, BULK_BYTES, CASE2_BYTES, STATE_COUNT,
    validate_capture as validate_firststep,
)
from tyres.reconstruction.qsa_convergence import completion_metric


KINDS = ("case2_first_display_exit", "case2_first_display_scheduled",
         "case2_success")


def validate_capture(out: Path, before: dict) -> dict:
    first = validate_firststep(out, before)
    previous = json.loads((out / "case2_first_step_scheduled.json").read_text())
    success_notice = json.loads((out / "success_completion.json").read_text())
    rows = []
    prior_calls = previous["ui_getter_calls"]
    for kind in KINDS:
        meta = json.loads((out / f"{kind}.json").read_text())
        raw = (out / f"{kind}.bin").read_bytes()
        if (len(raw) != CASE2_BYTES or meta["total_bytes"] != CASE2_BYTES or
                meta["sha256"] != digest(raw) or
                meta["qsa"] != before["qsa"] or
                meta["controller"] != before["controller"] or
                meta["thread"] != previous["thread"] or
                meta["state_begin"] != previous["state_begin"] or
                meta["profile_begin"] != previous["profile_begin"] or
                meta["cells_begin"] != previous["cells_begin"] or
                meta["selected_sections"] != [0, 1, 121] or
                tuple(r["label"] for r in meta["ranges"]) !=
                ("qsa_header", "scheduler_globals", "states", "profile",
                 "controller", "selected_bulk") or
                meta["ranges"][5]["offset"] != FULL_BYTES or
                meta["ranges"][5]["size"] != BULK_BYTES):
            raise ValueError(f"{kind}: packet identity/layout")
        header = raw[:0x2a0]
        step = struct.unpack_from("<I", header, 4)[0]
        test = struct.unpack_from("<I", header, 0x258)[0]
        counter = struct.unpack_from("<I", raw, 0x2a0 + 0x18)[0]
        if (test != 2 or step != meta["step"] or
                counter != meta["scheduler"]["counter"] or
                struct.unpack_from("<II", header, 0x118) != (2, 122) or
                header[0] != 1 or header[0x40] != 1 or
                struct.unpack_from("<d", header, 0x48)[0] !=
                AXES["GaugePressure"] + 101325. or
                struct.unpack_from("<d", header, 0x60)[0] !=
                AXES["CarcassTemperature"] or
                struct.unpack_from("<d", header, 0x68)[0] !=
                AXES["RotationSquared"]):
            raise ValueError(f"{kind}: structural condition")
        calls = meta["ui_getter_calls"]
        if (meta["ui_getter_count"] != len(calls) or len(calls) > 400 or
                calls[:len(prior_calls)] != prior_calls or
                any(c["index"] != i or c["thread"] != meta["thread"]
                    for i, c in enumerate(calls))):
            raise ValueError(f"{kind}: getter chronology")
        prior_calls = calls
        rows.append({"kind": kind, "packet_sha256": digest(raw),
                     "state_sha256": digest(raw[0x2d0:BASE_BYTES]),
                     "selected_bulk_sha256": digest(raw[FULL_BYTES:]),
                     "step": step, "scheduler_counter": counter,
                     "display_counter": meta["display_counter"],
                     "getter_count": len(calls)})
    exit_, scheduled, success = rows
    steps = success["step"] + 1
    if (exit_["step"] != 999 or scheduled["step"] != 999 or
            exit_["scheduler_counter"] != 68999 or
            scheduled["scheduler_counter"] != 69000 or
            not 1000 <= steps <= 60000 or steps % 1000 or
            success["scheduler_counter"] != 68000 + steps or
            success_notice["case2_steps"] != steps or
            success_notice["getter_count"] != success["getter_count"] or
            success_notice["case2_success_display"] != success["display_counter"] or
            success_notice["case0_steps"] != 20000 or
            success_notice["case1_steps"] != 48000):
        raise ValueError("Case-2 milestone/success chronology")
    raw = (out / "case2_success.bin").read_bytes()
    state = raw[0x2d0:BASE_BYTES]
    active = tuple(struct.unpack_from("<3d", state, i * 0xb0)
                   for i in range(NODES * 2))
    metric = completion_metric(active, total_mass=before["total_mass"],
                               full_state_count=STATE_COUNT,
                               section_count=122, axisymmetric=True)
    if not metric.complete:
        raise ValueError("Case-2 return signalled success without force convergence")
    return {"same_invocation": True, "firststep": first,
            "milestones": rows, "case2_completed_steps": steps,
            "computed_convergence": {"error_n": metric.combined_error,
                                     "threshold_n": metric.threshold,
                                     "complete": metric.complete},
            "case2_getters_at_first_display":
                json.loads((out / "case2_first_display_scheduled.json").read_text())
                    ["ui_getter_calls"][exit_["getter_count"]:
                                         scheduled["getter_count"]]}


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
        raise ValueError("Case-2 success hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": 2, "sections": 122,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "axis_force_prologue": PROLOGUES["axis_force"],
           "max_getters": 400}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout, "max_getters": 400}
    bridge = Path(__file__).with_name("capture_rf2_sport_case2_success_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observation = validate_capture(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Executable/TGM changed during Case-2 success capture")
    save_json(out / "observation.json", observation)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "packet_sha256": {row["kind"]: row["packet_sha256"]
                                for row in observation["milestones"]}})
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
