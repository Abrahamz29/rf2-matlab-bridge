"""Read-only full-state oracle at the first successful Sport225 Patch ID5.

Requires a fresh, idle, virgin one-point tTool process. The script attaches a
single bounded hook; it neither starts nor controls the simulator.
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
COUNT = NODES * 2 * SECTIONS
STATE_BYTES = COUNT * 0xb0
SAMPLE_BYTES = NODES * 13 * 0x20
LABELS = ("qsa_header", "full_state", "scheduler_globals", "record_header",
          "record_samples")
SIZES = (0x400, STATE_BYTES, 0x28, 0xb8, SAMPLE_BYTES)


def decode_success(meta: dict, raw: bytes, before: dict) -> dict:
    if (meta.get("kind") != "success" or meta.get("test_id") != 5 or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            meta.get("nodes") != NODES or meta.get("sections") != SECTIONS or
            meta.get("total_bytes") != len(raw) or meta.get("sha256") != digest(raw) or
            type(meta.get("thread")) is not int or meta["thread"] <= 0 or
            type(meta.get("step")) is not int or not 1 <= meta["step"] <= 1000000):
        raise ValueError("ID5 success packet identity/digest")
    if len(raw) != sum(SIZES) or len(meta.get("ranges", [])) != len(LABELS):
        raise ValueError("ID5 success packet shape")
    parts = {}
    offset = 0
    qsa_address = int(before["qsa"], 16)
    base = int(before["loaded_image_base"], 16)
    for index, (row, label, size) in enumerate(zip(meta["ranges"], LABELS, SIZES)):
        if (row.get("label") != label or row.get("offset") != offset or
                row.get("size") != size or not isinstance(row.get("address"), str)):
            raise ValueError(f"ID5 success range {label}")
        address = int(row["address"], 16)
        if (index == 0 and address != qsa_address or
                index == 2 and address != base + 0x4d1bfb0):
            raise ValueError(f"ID5 success range address {label}")
        parts[label] = raw[offset:offset + size]
        offset += size
    qsa = parts["qsa_header"]
    step = struct.unpack_from("<I", qsa, 4)[0]
    if (step != meta["step"] or qsa[0] != 0 or qsa[0x40] != 1 or
            struct.unpack_from("<II", qsa, 0x118) != (2, SECTIONS) or
            struct.unpack_from("<I", qsa, 0x258)[0] != 5):
        raise ValueError("ID5 success QSA controls")
    if (int(meta["ranges"][1]["address"], 16) != struct.unpack_from("<Q", qsa, 0x150)[0] or
            int(meta["ranges"][1]["address"], 16) + STATE_BYTES !=
            struct.unpack_from("<Q", qsa, 0x158)[0] or
            int(meta["ranges"][3]["address"], 16) != struct.unpack_from("<Q", qsa, 0x3d8)[0] or
            int(meta["ranges"][3]["address"], 16) + 10*0xb8 >
            struct.unpack_from("<Q", qsa, 0x3e0)[0] or
            int(meta["ranges"][4]["address"], 16) !=
            struct.unpack_from("<Q", parts["record_header"], 0xa0)[0] or
            int(meta["ranges"][4]["address"], 16) + SAMPLE_BYTES !=
            struct.unpack_from("<Q", parts["record_header"], 0xa8)[0]):
        raise ValueError("ID5 success allocation identity")
    pressure = struct.unpack_from("<d", qsa, 0x48)[0]
    temperature, speed = struct.unpack_from("<2d", qsa, 0x60)
    if (pressure, temperature, speed) != (AXES["GaugePressure"] + 101325.,
                                          AXES["CarcassTemperature"], 0.):
        raise ValueError("ID5 success operating point")
    ramp, damping, plane, goal = (struct.unpack_from("<d", qsa, x)[0]
                                  for x in (0x18, 0x28, 0x88, 0x90))
    if not all(math.isfinite(x) for x in (ramp, damping, plane, goal)):
        raise ValueError("ID5 success nonfinite controls")
    state = parts["full_state"]
    for i in range(COUNT):
        values = (*struct.unpack_from("<9d", state, i*0xb0),
                  struct.unpack_from("<d", state, i*0xb0+0x48)[0])
        if not all(math.isfinite(x) for x in values):
            raise ValueError("ID5 success nonfinite dynamic state")
    history = parts["scheduler_globals"]
    prev, prevprev, ref, counter, stagnant = struct.unpack_from("<3dI4xI", history)
    if not all(math.isfinite(x) for x in (prev, prevprev, ref)):
        raise ValueError("ID5 success nonfinite scheduler")
    if parts["record_header"][0x80] != 1:
        raise ValueError("ID5 success raw record incomplete")
    if not all(math.isfinite(x) for x in struct.unpack(
            "<" + "d"*(SAMPLE_BYTES//8), parts["record_samples"])):
        raise ValueError("ID5 success nonfinite raw samples")
    return {"test_id": 5, "step": step, "thread": meta["thread"],
            "state_sha256": digest(state), "record_sha256": digest(parts["record_header"] + parts["record_samples"]),
            "scheduler": {"previous_mean": prev, "previous_previous_mean": prevprev,
                          "reference_mean": ref, "counter": counter,
                          "stagnant_samples": stagnant},
            "controls": {"ramp": ramp, "damping": damping,
                         "plane_height_m": plane, "goal_load_n": goal},
            "packet_sha256": digest(raw), "limitation":
            "Native final state, not a source-generated contact solution."}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError("Fresh output and bounded timeout required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if template.count("const cfg=CONFIG") != 1:
        raise ValueError("ID5 success hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"],
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex()}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_sport_patch_success_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    meta = json.loads((out / "success-ranges.json").read_text(encoding="utf-8"))
    observed = decode_success(meta, (out / "success.bin").read_bytes(), before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during ID5 success capture")
    save_json(out / "observation.json", observed)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA, "tgm_sha256": PROBE_SHA,
              "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "packet_sha256": observed["packet_sha256"]})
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
