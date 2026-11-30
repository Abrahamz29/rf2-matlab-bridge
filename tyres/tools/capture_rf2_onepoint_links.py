"""Capture one R1 one-point Fy call around the link kernel at step 24.

Import is offline/read-only. A live attach requires an explicit CLI invocation;
the script never starts or controls tTool. The two packets contain native state
vectors and QSA pressure controls at exact instruction boundaries.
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
SIGNATURES = {"pre_pressure": "f20f10b528010000448bae1c010000"}
COUNT = 69 * 2 * 210
STATE_SIZE = 0xB0
STATE_BYTES = COUNT * STATE_SIZE
CONTROL_BYTES = 0x30
PROFILE_BYTES = 69 * 0x2D0
PAYLOAD_SIZE = STATE_BYTES + CONTROL_BYTES
PHASES = ("post_bulk", "pre_pressure")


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
    profile_bytes = None
    for phase in PHASES:
        meta = json.loads((out / f"{phase}.json").read_text(encoding="utf-8"))
        raw = (out / f"{phase}.bin").read_bytes()
        if ((meta.get("kind"), meta.get("phase"), meta.get("qsa"), meta.get("controller"), meta.get("target_step")) !=
                ("stage", phase, before["qsa"], before["controller"], target_step)):
            raise ValueError("Stage identity")
        current_profile_bytes = meta.get("profile_bytes", 0)
        if current_profile_bytes not in (0, PROFILE_BYTES) or (
                profile_bytes is not None and current_profile_bytes != profile_bytes):
            raise ValueError("Profile byte budget changed")
        profile_bytes = current_profile_bytes
        if (len(raw) != PAYLOAD_SIZE + profile_bytes or meta.get("total_bytes") != len(raw) or
                meta.get("state_bytes") != STATE_BYTES or meta.get("control_bytes") != CONTROL_BYTES or
                digest(raw) != meta.get("sha256") or type(meta.get("thread")) is not int or
                meta.get("pressure_pre_rva") != "0xb88c1" or
                meta.get("bulk_rva") != "0xba210" or
                meta.get("control_begin") != hex(int(before["qsa"], 16) + 0x30)):
            raise ValueError("Stage payload/boundary")
        packets.append((meta, raw))
    if len({meta["thread"] for meta, _ in packets}) != 1 or packets[0][0]["thread"] != completion.get("thread"):
        raise ValueError("Stage thread changed")
    if len({meta["state_begin"] for meta, _ in packets}) != 1:
        raise ValueError("State allocation changed")
    if profile_bytes and (len({meta["profile_begin"] for meta, _ in packets}) != 1 or
                          len({raw[PAYLOAD_SIZE:] for _, raw in packets}) != 1):
        raise ValueError("Prepared profile changed inside force call")
    stages = {phase: raw for phase, (_, raw) in zip(PHASES, packets)}
    controls = {phase: raw[STATE_BYTES:PAYLOAD_SIZE] for phase, raw in stages.items()}
    if len(set(controls.values())) != 1:
        raise ValueError("QSA controls changed inside force call")
    control = next(iter(controls.values()))
    outer_pa = struct.unpack_from("<d", control, 0x08)[0]  # QSA +0x38
    mode = control[0x10]  # QSA +0x40
    inner_pa = struct.unpack_from("<d", control, 0x18)[0]  # QSA +0x48
    if not (math.isfinite(outer_pa) and outer_pa > 0 and mode == 1 and
            math.isfinite(inner_pa) and inner_pa > 0):
        raise ValueError("Invalid QSA pressure controls")
    summary = {"sum": 0.0, "max": 0.0, "endpoints": []}
    for i in range(COUNT):
        offset = i * STATE_SIZE
        force = {phase: struct.unpack_from("<3d", raw, offset)
                 for phase, raw in stages.items()}
        if not all(math.isfinite(v) for f in force.values() for v in f):
            raise ValueError("Nonfinite force")
        # The link kernel only writes force+0..+0x10. Identical remaining
        # bytes gate comparison against the same structural state epoch.
        if len({raw[offset + 24:offset + STATE_SIZE] for raw in stages.values()}) != 1:
            raise ValueError("Nonforce state changed across link kernel")
        section, rem = divmod(i, 138)
        layer, node = divmod(rem, 69)
        delta = tuple(b - a for a, b in zip(force["post_bulk"], force["pre_pressure"]))
        norm = math.hypot(*delta)
        summary["sum"] += norm
        summary["max"] = max(summary["max"], norm)
        if node in (0, 68):
            summary["endpoints"].append((norm, i, section, layer, node,
                                         force["post_bulk"], force["pre_pressure"], delta))
    summary["endpoints"].sort(reverse=True)
    result = {"all_mean_delta_n": summary["sum"] / COUNT,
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
            "profile_bytes": profile_bytes,
            "profile_sha256": digest(packets[0][1][PAYLOAD_SIZE:]) if profile_bytes else None,
            "qsa_controls": {"raw_hex": control.hex(), "outer_pressure_pa": outer_pa,
                             "pressure_mode": mode, "selected_inner_pressure_pa": inner_pa,
                             "offsets": {"outer": "+0x38", "mode": "+0x40", "inner": "+0x48"}},
            "link_delta": result,
            "scope": "Same native Fy step-24 force call: after bulk/before links and after links/before pressure; no convergence or completed lookup claim"}


def run(pid: int, tgm: Path, out: Path, *, timeout: int = 900, target_step: int = 24,
        capture_profile: bool = False) -> Path:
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
               outer_profile=[p["outer"] for p in before["profile"]], target_step=target_step,
               capture_profile=capture_profile)
    source = Path(__file__).with_suffix(".js").read_text(encoding="utf-8").replace(
        "const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    bridge = Path(__file__).with_name("capture_rf2_onepoint_links_bridge.mjs")
    request = dict(pid=pid, script=source, out=str(out.resolve()), qsa=before["qsa"],
                   controller=before["controller"], timeout=timeout, target_step=target_step,
                   capture_profile=capture_profile)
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
    parser.add_argument("--capture-profile", action="store_true")
    args = parser.parse_args()
    print(run(args.pid, args.tgm, args.out, timeout=args.timeout, target_step=args.target_step,
              capture_profile=args.capture_profile))


if __name__ == "__main__":
    main()
