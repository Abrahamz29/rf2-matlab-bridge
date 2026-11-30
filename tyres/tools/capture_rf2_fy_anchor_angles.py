"""Capture the native R1 QSA sine/cosine values used in first Fy force assembly.

Importing this module never attaches to tTool. A live run is explicit and
requires an idle, virgin, source-hashed R1 instance. Only register values from
six known callsites inside one force invocation are retained.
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

from capture_rf2_fy_force_stages import (
    PROLOGUES, SOURCE_SHA, TGM_SHA, STATE_COUNT, digest, save_json, validate_idle,
)

IMAGE_BASE = 0x140000000
# Retained unpacked-memory PE. Each E8 rel32 target is checked in the test.
ANALYSIS_PE_SHA = "f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa"
CALLS = (
    (0, "sin", 0xB8E55, "e876604a00"),
    (0, "cos", 0xB8E60, "e8bb584a00"),
    (1, "sin", 0xB9B0B, "e8c0534a00"),
    (1, "cos", 0xB9B1F, "e8fc4b4a00"),
    (2, "sin", 0xB9FA9, "e8224f4a00"),
    (2, "cos", 0xB9FBD, "e85e474a00"),
)
MAX_EVENTS = 6 * 210
ANGLES = 210


def _f64(hex_bytes: str) -> float:
    if not isinstance(hex_bytes, str) or len(hex_bytes) != 16:
        raise ValueError("Expected eight register bytes")
    return struct.unpack("<d", bytes.fromhex(hex_bytes))[0]


def validate_trace(trace: dict, before: dict) -> dict:
    if (trace.get("kind"), trace.get("qsa"), trace.get("controller"),
            trace.get("target_step")) != ("angle_trace", before["qsa"], before["controller"], 1):
        raise ValueError("Angle trace source/step identity")
    if type(trace.get("thread")) is not int or trace.get("force_callsite_rva") != "0x9a3edd":
        raise ValueError("Angle trace thread/force callsite")
    events = trace.get("events")
    if not isinstance(events, list) or not 0 < len(events) <= MAX_EVENTS:
        raise ValueError("Angle trace event bound")
    allowed = {(site, kind): hex(rva + 5) for site, kind, rva, _ in CALLS}
    groups: dict[int, list[dict]] = {0: [], 1: [], 2: []}
    for event in events:
        if not isinstance(event, dict):
            raise ValueError("Angle trace event shape")
        site, kind = event.get("site"), event.get("kind")
        if type(site) is not int or (site, kind) not in allowed or event.get("return_rva") != allowed[(site, kind)]:
            raise ValueError("Unexpected trig callsite")
        source = _f64(event.get("input_le64"))
        result = _f64(event.get("output_le64"))
        if not math.isfinite(source) or not math.isfinite(result) or abs(result) > 1.0:
            raise ValueError("Invalid trig register value")
        groups[site].append(event)
    candidates = []
    site_counts = {}
    for site, rows in groups.items():
        site_counts[str(site)] = len(rows)
        if not rows:
            continue
        if len(rows) % 2 or len(rows) > ANGLES * 2:
            raise ValueError("Unpaired or excessive trig callsite sequence")
        pairs = []
        for i in range(len(rows) // 2):
            sine, cosine = rows[i * 2:i * 2 + 2]
            if sine["kind"] != "sin" or cosine["kind"] != "cos" or sine["input_le64"] != cosine["input_le64"]:
                raise ValueError("Sin/cos pair order or input changed")
            angle = _f64(sine["input_le64"])
            expected = (float(i) * math.tau) / float(ANGLES)
            pairs.append({"section": i, "input_le64": sine["input_le64"],
                          "sin_le64": sine["output_le64"], "cos_le64": cosine["output_le64"],
                          "angle_matches_python_binary": angle == expected})
        if len(pairs) == ANGLES and all(item["angle_matches_python_binary"] for item in pairs):
            candidates.append({"site": site, "pairs": pairs})
    if not candidates:
        raise ValueError("No 210-section native angle sequence")
    return {"target_step": 1, "thread": trace["thread"],
            "events": len(events), "site_event_counts": site_counts,
            "candidate_sites": [item["site"] for item in candidates],
            "candidate_210_pairs": candidates,
            "scope": "First virgin Fy force invocation; all matching callsites retained, anchor attribution requires force cross-check"}


def run(pid: int, tgm: Path, out: Path, *, timeout: int = 900) -> Path:
    if out.exists() or not 1 <= timeout <= 7200 or digest(tgm.read_bytes()) != TGM_SHA:
        raise ValueError("Fresh output, exact R1 TGM and bounded timeout required")
    from capture_rf2_qsa_snapshot import capture
    before = capture(pid, tgm)
    validate_idle(before)
    if digest(Path(before["source"]).read_bytes()) != SOURCE_SHA:
        raise ValueError("Source executable changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "target_step": 1,
           "state_count": STATE_COUNT, "prologues": PROLOGUES,
           "outer_profile": [x["outer"] for x in before["profile"]],
           "calls": [{"site": s, "kind": k, "rva": r, "bytes": b} for s, k, r, b in CALLS]}
    source = Path(__file__).with_suffix(".js").read_text(encoding="utf-8").replace(
        "const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    bridge = Path(__file__).with_name("capture_rf2_fy_anchor_angles_bridge.mjs")
    request = {"pid": pid, "script": source, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"], "timeout": timeout}
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    raw = (out / "trace.json").read_bytes()
    trace = json.loads(raw)
    report = validate_trace(trace, before)
    if digest(Path(before["source"]).read_bytes()) != SOURCE_SHA or digest(tgm.read_bytes()) != TGM_SHA:
        raise ValueError("Source changed during capture")
    save_json(out / "observation.json", report)
    save_json(out / "manifest.json", {"source_sha256": SOURCE_SHA, "tgm_sha256": TGM_SHA,
              "analysis_pe_sha256": ANALYSIS_PE_SHA, "script_sha256": digest(source.encode()),
              "trace_sha256": hashlib.sha256(raw).hexdigest(), "pid": pid,
              "candidate_sites": report["candidate_sites"],
              "limitations": ["Frida changes timing", "Only first Fy force invocation",
                              "Native angle pair identity requires downstream force comparison"]})
    return out


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pid", type=int)
    p.add_argument("tgm", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--timeout", type=int, default=900)
    a = p.parse_args()
    print(run(a.pid, a.tgm, a.out, timeout=a.timeout))


if __name__ == "__main__":
    main()
