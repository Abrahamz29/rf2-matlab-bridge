"""Capture one R1 one-point Fy call around pressure and anchor at step 24.

Import is offline/read-only. A live attach requires an explicit CLI invocation;
the script never starts or controls tTool. The three packets contain native state
vectors at exact instruction boundaries, not a converged tyre-force matrix.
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

from capture_rf2_fy_force_stages import PROLOGUES, SOURCE_SHA, digest, save_json

TGM_SHA = "5f5edf9455e58bb2514d9a3bd6080110b41744817c17684b0964d9a6cfddba0f"
ANALYSIS_PE_SHA = "f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa"
SIGNATURES = {"pre_pressure": "f20f10b528010000448bae1c010000",
              "pre": "450f57d2448bbe1c0100004533ed",
              "post": "4d8bd54585ff0f8443010000498b"}
COUNT = 69 * 2 * 210
STATE_SIZE = 0xB0
PAYLOAD_SIZE = COUNT * STATE_SIZE
PHASES = ("pre_pressure", "pre_anchor", "post_anchor")


def validate_idle(before: dict) -> None:
    if (before.get("source_sha256"), before.get("tgm_sha256")) != (SOURCE_SHA, TGM_SHA):
        raise ValueError("Wrong ModMode/one-point R1 identity")
    if (before.get("nodes"), before.get("layers"), before.get("sections")) != (69, 2, 210):
        raise ValueError("Wrong state dimensions")
    if before.get("step_counter") != 0xFFFFFFFF or any(before["ui_flags"].values()):
        raise ValueError("Require virgin idle QSA")
    scheduler = before["automatic_scheduler"]
    if not scheduler["adaptive_history_stable"] or scheduler["before"]["adaptive_history"]["counter"] != 0:
        raise ValueError("Require stable virgin automatic scheduler")
    states = before["states"]
    if len(states) != COUNT or any(any(v != 0.0 for v in (*s["force"], *s["velocity"], *s["previous_force"])) for s in states):
        raise ValueError("Nonvirgin force/velocity/previous force")
    if len(before["profile"]) != 69:
        raise ValueError("Profile length")


def validate_capture(out: Path, before: dict, *, target_step: int = 24) -> dict:
    if target_step != 24:
        raise ValueError("Exactly Fy step 24 required")
    completion = json.loads((out / "completion.json").read_text(encoding="utf-8"))
    if (completion.get("kind"), completion.get("qsa"), completion.get("controller"), completion.get("target_step")) != ("complete", before["qsa"], before["controller"], target_step):
        raise ValueError("Completion identity")
    packets = []
    for phase in PHASES:
        meta = json.loads((out / f"{phase}.json").read_text(encoding="utf-8"))
        raw = (out / f"{phase}.bin").read_bytes()
        if ((meta.get("kind"), meta.get("phase"), meta.get("qsa"), meta.get("controller"), meta.get("target_step")) !=
                ("stage", phase, before["qsa"], before["controller"], target_step)):
            raise ValueError("Stage identity")
        if (len(raw) != PAYLOAD_SIZE or meta.get("total_bytes") != PAYLOAD_SIZE or
                digest(raw) != meta.get("sha256") or type(meta.get("thread")) is not int or
                meta.get("pressure_pre_rva") != "0xb88c1" or
                meta.get("anchor_pre_rva") != "0xb8dfc" or meta.get("anchor_post_rva") != "0xb9015"):
            raise ValueError("Stage payload/boundary")
        packets.append((meta, raw))
    if len({meta["thread"] for meta, _ in packets}) != 1 or packets[0][0]["thread"] != completion.get("thread"):
        raise ValueError("Stage thread changed")
    if len({meta["state_begin"] for meta, _ in packets}) != 1:
        raise ValueError("State allocation changed")
    stages = {phase: raw for phase, (_, raw) in zip(PHASES, packets)}
    deltas = {"pressure": {"sum": 0.0, "max": 0.0, "endpoints": []},
              "anchor": {"sum": 0.0, "max": 0.0, "endpoints": []}}
    for i in range(COUNT):
        offset = i * STATE_SIZE
        force = {phase: struct.unpack_from("<3d", raw, offset)
                 for phase, raw in stages.items()}
        if not all(math.isfinite(v) for f in force.values() for v in f):
            raise ValueError("Nonfinite force")
        # Pressure and anchor only write force+0..+0x10; neither is an
        # integration/plane phase. Identical remaining bytes gate the epoch.
        if len({raw[offset + 24:offset + STATE_SIZE] for raw in stages.values()}) != 1:
            raise ValueError("Nonforce state changed across pressure/anchor")
        section, rem = divmod(i, 138)
        layer, node = divmod(rem, 69)
        for name, first, last in (("pressure", "pre_pressure", "pre_anchor"),
                                  ("anchor", "pre_anchor", "post_anchor")):
            delta = tuple(b - a for a, b in zip(force[first], force[last]))
            norm = math.hypot(*delta)
            summary = deltas[name]
            summary["sum"] += norm
            summary["max"] = max(summary["max"], norm)
            if node in (0, 68):
                summary["endpoints"].append((norm, i, section, layer, node,
                                             force[first], force[last], delta))
    result = {}
    for name, summary in deltas.items():
        summary["endpoints"].sort(reverse=True)
        result[name] = {"all_mean_delta_n": summary["sum"] / COUNT,
                        "all_max_delta_n": summary["max"],
                        "largest_endpoint_deltas": [dict(norm_n=n, index=i,
                                                         section=s, layer=l, node=p,
                                                         before_xyz_n=a, after_xyz_n=b,
                                                         delta_xyz_n=d)
                                                    for n, i, s, l, p, a, b, d
                                                    in summary["endpoints"][:16]]}
    return {"source_sha256": SOURCE_SHA, "tgm_sha256": TGM_SHA,
            "analysis_pe_sha256": ANALYSIS_PE_SHA, "target_step": target_step,
            "thread": packets[0][0]["thread"], "state_begin": packets[0][0]["state_begin"],
            "raw_sha256": {phase: meta["sha256"] for phase, (meta, _) in zip(PHASES, packets)},
            "delta": result,
            "scope": "Same native Fy step-24 force call: after links/before pressure, before anchor, after anchor; no convergence or completed lookup claim"}


def run(pid: int, tgm: Path, out: Path, *, timeout: int = 900, target_step: int = 24) -> Path:
    if out.exists() or not 1 <= timeout <= 7200 or target_step != 24 or digest(tgm.read_bytes()) != TGM_SHA:
        raise ValueError("Fresh output, exact one-point R1 TGM, step 24 and bounded timeout required")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from capture_rf2_qsa_snapshot import capture
    before = capture(pid, tgm)
    validate_idle(before)
    if digest(Path(before["source"]).read_bytes()) != SOURCE_SHA:
        raise ValueError("Source changed before attach")
    binding = Path("C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js")
    if not binding.is_file():
        raise FileNotFoundError(binding)
    cfg = dict(base=before["loaded_image_base"], qsa=before["qsa"], controller=before["controller"],
               prologues=PROLOGUES, signatures=SIGNATURES,
               outer_profile=[p["outer"] for p in before["profile"]], target_step=target_step)
    source = Path(__file__).with_suffix(".js").read_text(encoding="utf-8").replace(
        "const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    bridge = Path(__file__).with_name("capture_rf2_onepoint_pressure_anchor_bridge.mjs")
    request = dict(pid=pid, script=source, out=str(out.resolve()), qsa=before["qsa"],
                   controller=before["controller"], timeout=timeout, target_step=target_step)
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    report = validate_capture(out, before, target_step=target_step)
    if digest(tgm.read_bytes()) != TGM_SHA or digest(Path(before["source"]).read_bytes()) != SOURCE_SHA:
        raise ValueError("Source/TGM changed during capture")
    save_json(out / "observation.json", report)
    save_json(out / "manifest.json", dict(source_sha256=SOURCE_SHA, tgm_sha256=TGM_SHA,
              analysis_pe_sha256=ANALYSIS_PE_SHA, script_sha256=digest(source.encode()), pid=pid,
              configuration={k: v for k, v in cfg.items() if k != "outer_profile"},
              observation=report, limitations=["Frida changes timing", "One force call only; no completed QSA lookup"]))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--target-step", type=int, choices=(24,), default=24)
    args = parser.parse_args()
    print(run(args.pid, args.tgm, args.out, timeout=args.timeout, target_step=args.target_step))


if __name__ == "__main__":
    main()
