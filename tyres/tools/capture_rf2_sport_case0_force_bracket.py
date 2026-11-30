"""Read-only bracket of the first Sport225 case-0 axisymmetric force call.

Attach only to a fresh, idle one-point tTool process. The Frida hook observes
one automated first step and returns after the first 0b7280 call; UI control
is deliberately external to this recorder.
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

SECTIONS = 122
LAYERS = 2
STATE_COUNT = NODES * LAYERS * SECTIONS
STATE_BYTES = STATE_COUNT * 0xB0
PROFILE_BYTES = NODES * 0x2D0
LABELS = ("qsa_header", "scheduler_globals", "states", "total_mass", "profile")
SIZES = (0x2A0, 0x30, STATE_BYTES, 8, PROFILE_BYTES)
PACKET_BYTES = sum(SIZES)
PHASES = ("pre", "post")
PROLOGUES = {"step": "488bc45556574154415541564157",
             "axis_force": "488bc4f20f114810555657415441"}


def _decode(meta: dict, raw: bytes, before: dict, phase: str) -> dict:
    if (meta.get("kind") != "force_stage" or meta.get("phase") != phase or
            meta.get("test_id") != 0 or meta.get("counter") != 0 or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            meta.get("loaded_image_base") != before["loaded_image_base"] or
            type(meta.get("thread")) is not int or
            meta.get("return_rva") != "0x9a3ed6" or
            meta.get("refresh") != 1 or
            meta.get("total_bytes") != PACKET_BYTES or len(raw) != PACKET_BYTES or
            meta.get("sha256") != digest(raw)):
        raise ValueError("Case-0 force packet identity/hash")
    ranges = meta.get("ranges")
    if not isinstance(ranges, list) or len(ranges) != len(LABELS):
        raise ValueError("Case-0 force ranges")
    spans = {}
    offset = 0
    for row, label, size in zip(ranges, LABELS, SIZES):
        if (row.get("label") != label or row.get("size") != size or
                row.get("offset") != offset or not isinstance(row.get("address"), str)):
            raise ValueError("Case-0 force range labels/size")
        spans[label] = (int(row["address"], 16), raw[offset:offset + size])
        offset += size
    qsa = int(before["qsa"], 16)
    base = int(before["loaded_image_base"], 16)
    header = spans["qsa_header"][1]
    state_begin, state_end = struct.unpack_from("<QQ", header, 0x150)
    profile_begin, profile_end = struct.unpack_from("<QQ", header, 0x100)
    if (spans["qsa_header"][0] != qsa or
            spans["scheduler_globals"][0] != base + 0x4D1BFB0 or
            spans["states"][0] != state_begin or state_end - state_begin != STATE_BYTES or
            spans["total_mass"][0] != qsa + 0xA88 or
            spans["profile"][0] != profile_begin or
            profile_end - profile_begin != PROFILE_BYTES or
            meta.get("state_begin") != hex(state_begin) or
            meta.get("profile_begin") != hex(profile_begin) or
            header[0] != 1 or header[0x40] != 1 or
            struct.unpack_from("<I", header, 4)[0] != 0 or
            struct.unpack_from("<I", header, 0x258)[0] != 0 or
            struct.unpack_from("<II", header, 0x118) != (LAYERS, SECTIONS)):
        raise ValueError("Case-0 force allocation/mode")
    pressure = struct.unpack_from("<d", header, 0x48)[0]
    if (pressure != AXES["GaugePressure"] + 101325. or
            struct.unpack_from("<d", header, 0x60)[0] != AXES["CarcassTemperature"] or
            struct.unpack_from("<d", header, 0x68)[0] != 0. or
            meta.get("pressure_low64") != struct.pack("<d", pressure).hex()):
        raise ValueError("Case-0 force pressure/axes/register")
    mass = struct.unpack("<d", spans["total_mass"][1])[0]
    if not math.isfinite(mass) or mass <= 0 or mass != before["total_mass"]:
        raise ValueError("Case-0 force total mass")
    state_raw = spans["states"][1]
    profile_raw = spans["profile"][1]
    for i, row in enumerate(before["profile"]):
        if struct.unpack_from("<3d", profile_raw, i * 0x2D0) != tuple(row["outer"]):
            raise ValueError("Case-0 force outer profile")
    return {"phase": phase, "thread": meta["thread"], "packet_sha256": digest(raw),
            "state_sha256": digest(state_raw), "profile_sha256": digest(profile_raw),
            "state_begin": meta["state_begin"], "profile_begin": meta["profile_begin"],
            "pressure_pa": pressure, "refresh": 1,
            "force_first_xyz_n": struct.unpack_from("<3d", state_raw),
            "previous_force_first_xyz_n": struct.unpack_from("<3d", state_raw, 0x98),
            "scheduler_counter": struct.unpack_from("<I", spans["scheduler_globals"][1], 0x18)[0]}


def validate_capture(folder: Path, before: dict) -> dict:
    packet = {}
    for phase in PHASES:
        meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        raw = (folder / f"{phase}.bin").read_bytes()
        packet[phase] = (_decode(meta, raw, before, phase), raw)
    finish = json.loads((folder / "completion.json").read_text(encoding="utf-8"))
    if (finish.get("kind") != "complete" or finish.get("test_id") != 0 or
            finish.get("qsa") != before["qsa"] or
            finish.get("thread") != packet["pre"][0]["thread"] or
            finish.get("thread") != packet["post"][0]["thread"] or
            any(packet["pre"][0][k] != packet["post"][0][k]
                for k in ("state_begin", "profile_begin", "pressure_pa", "refresh"))):
        raise ValueError("Case-0 force completion/continuity")
    pre, post = packet["pre"][1], packet["post"][1]
    state_offset = SIZES[0] + SIZES[1]
    a = memoryview(pre)[state_offset:state_offset + STATE_BYTES]
    b = memoryview(post)[state_offset:state_offset + STATE_BYTES]
    force_changes = sum(a[i*0xB0:i*0xB0+24] != b[i*0xB0:i*0xB0+24]
                        for i in range(STATE_COUNT))
    for i in range(STATE_COUNT):
        for offset, size in ((0x18, 0x38), (0x98, 24)):
            if a[i*0xB0+offset:i*0xB0+offset+size] != b[i*0xB0+offset:i*0xB0+offset+size]:
                raise ValueError("Case-0 motion/mass/previous force changed within assembler")
    return {"phases": [packet[p][0] for p in PHASES],
            "changed_force_rows": force_changes,
            "scope": "First case-0 b7280 force call only; no TGM-only parity inferred"}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 600) -> Path:
    if out.exists() or not 1 <= timeout <= 7200 or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Fresh output, bounded timeout and exact Sport225 TGM required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if template.count("const cfg=CONFIG") != 1 or template.count("0x9a3ed6") < 1:
        raise ValueError("Force-hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "sections": SECTIONS, "layers": LAYERS,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "prologues": PROLOGUES}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    bridge = Path(__file__).with_name("capture_rf2_sport_case0_force_bracket_bridge.mjs")
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout}
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observed = validate_capture(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during force bracket")
    save_json(out / "observation.json", observed)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "pre_sha256": observed["phases"][0]["packet_sha256"],
              "post_sha256": observed["phases"][1]["packet_sha256"]})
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
