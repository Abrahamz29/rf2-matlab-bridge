"""Capture one first Sport225 PatchV1 contact-solver force step, read-only.

The four packets observe the first FUN_1409a3cd0 invocation after prepared
automated ID 5: step entry, force entry, post-bulk and force return. They do
not launch or control tTool.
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
from capture_rf2_sport_qsa_matrix_probe import (
    AXES, NODES, PROBE_SHA, probe_record, validate_idle,
)


LAYERS = 2
SECTIONS = 122
STATE_COUNT = NODES * LAYERS * SECTIONS
STATE_BYTES = STATE_COUNT * 0xb0
SAMPLE_BYTES = NODES * 13 * 0x20
PHASES = ("step_entry", "force_entry", "post_bulk", "force_exit")
COMMON_LABELS = ("qsa_header", "qsa_contact_controls", "scheduler_globals",
                 "record_header", "record_samples", "states")
COMMON_SIZES = (0x2a0, 0x28, 0x30, 0xb8, SAMPLE_BYTES, STATE_BYTES)


def decode_stage(meta: dict, raw: bytes, before: dict, phase: str) -> dict:
    if phase not in PHASES:
        raise ValueError("Unknown Sport step phase")
    if (meta.get("kind") != "stage" or meta.get("phase") != phase or
            meta.get("test_id") != 5 or meta.get("step") != 0 or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            meta.get("total_bytes") != len(raw) or meta.get("sha256") != digest(raw)):
        raise ValueError("Sport step phase identity/digest")
    labels = COMMON_LABELS + (("profile",) if phase == "step_entry" else ())
    sizes = COMMON_SIZES + ((NODES * 0x2d0,) if phase == "step_entry" else ())
    rows = meta.get("ranges", [])
    if len(rows) != len(labels):
        raise ValueError("Sport step phase range count")
    spans = {}
    offset = 0
    for row, label, size in zip(rows, labels, sizes):
        if (row.get("label") != label or row.get("offset") != offset or
                row.get("size") != size or not isinstance(row.get("address"), str)):
            raise ValueError(f"Sport step phase range {label}")
        spans[label] = raw[offset:offset + size]
        offset += size
    if offset != len(raw):
        raise ValueError("Sport step phase length")
    qsa = spans["qsa_header"]
    if (qsa[0] != 0 or qsa[0x40] != 1 or
            struct.unpack_from("<II", qsa, 0x118) != (LAYERS, SECTIONS) or
            struct.unpack_from("<I", qsa, 0x258)[0] != 5 or
            struct.unpack_from("<I", qsa, 4)[0] !=
            (0xffffffff if phase == "step_entry" else 0)):
        raise ValueError("Sport step QSA mode/dimensions/counter")
    pressure = struct.unpack_from("<d", qsa, 0x48)[0]
    temperature, speed = struct.unpack_from("<2d", qsa, 0x60)
    if (pressure, temperature, speed) != (AXES["GaugePressure"] + 101325.0,
                                           AXES["CarcassTemperature"], 0.0):
        raise ValueError("Sport step operating point")
    normal = struct.unpack_from("<3d", qsa, 0x70)
    plane = struct.unpack_from("<d", qsa, 0x88)[0]
    if not all(math.isfinite(x) for x in (*normal, plane)):
        raise ValueError("Sport step plane controls")
    globals_ = spans["scheduler_globals"]
    means = struct.unpack_from("<3d", globals_)
    if not all(math.isfinite(x) for x in means):
        raise ValueError("Sport step residual history")
    return {"phase": phase, "raw_sha256": digest(raw), "state_sha256": digest(spans["states"]),
            "state_nodes": STATE_COUNT, "state_bytes": STATE_BYTES,
            "step_counter": struct.unpack_from("<I", qsa, 4)[0],
            "pressure_pa": pressure, "temperature_k": temperature,
            "speed_rad_s": speed, "plane_normal": normal, "plane_height_m": plane,
            "scheduler": {"recent_means": means,
                          "step_counter": struct.unpack_from("<I", globals_, 0x18)[0],
                          "stagnant_samples": struct.unpack_from("<I", globals_, 0x20)[0]},
            "profile_sha256": digest(spans["profile"]) if phase == "step_entry" else None}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 1800) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError("Fresh output and bounded timeout required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_idle(before, pid)
    expected = {"previous_mean": 0.0, "previous_previous_mean": 0.0,
                "reference_mean": 0.0, "counter": 0, "stagnant_samples": 0}
    scheduler = before["automatic_scheduler"]
    if (scheduler["before"]["adaptive_history"] != expected or
            scheduler["after"]["adaptive_history"] != expected):
        raise ValueError("Require virgin scheduler")
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if template.count("const cfg=CONFIG") != 1:
        raise ValueError("Sport step hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": LAYERS, "sections": SECTIONS,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex()}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_sport_patch_step_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observations = []
    state_begin = profile_begin = thread = None
    for phase in PHASES:
        meta = json.loads((out / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        if state_begin is None:
            state_begin, profile_begin, thread = (
                meta["state_begin"], meta["profile_begin"], meta["thread"])
        if (meta["state_begin"], meta["profile_begin"], meta["thread"]) != (
                state_begin, profile_begin, thread):
            raise ValueError("Sport step native allocation/thread changed")
        observations.append(decode_stage(meta, (out / f"{phase}.bin").read_bytes(),
                                         before, phase))
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during Sport step capture")
    save_json(out / "observation.json", {"phases": observations})
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "phase_sha256": {row["phase"]: row["raw_sha256"] for row in observations}})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    print(capture_probe(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
