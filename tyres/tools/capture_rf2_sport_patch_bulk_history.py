"""Read-only, same-call pre/post bulk oracle for Sport225 Patch test 5, step 538.

The native hook captures initialized node forces, all prepared cell records
(including retained rotation matrices), and color-group pointer order before
the bulk pass, followed by node forces after it. It never controls tTool.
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
from capture_rf2_sport_qsa_matrix_probe import (
    AXES, NODES, PROBE_SHA, probe_record,
)
from capture_rf2_sport_patch_step import LAYERS, SECTIONS, STATE_COUNT, STATE_BYTES

STEP = 538
CELL_COUNT = SECTIONS * (NODES - 1)
CELL_SIZE = 0xbf8
CHUNK_CELLS = 512
CHUNKS = (CELL_COUNT + CHUNK_CELLS - 1) // CHUNK_CELLS
COLOR_COUNTS = (1464, 1464, 0, 0, 1464, 1464, 0, 0)
EXPECTED = ("pre", "groups", *(f"cells-{i:02d}" for i in range(CHUNKS)), "post")


def validate_bulk_idle(before: dict, pid: int) -> None:
    """Require a virgin solve state; idle display force scratch may fluctuate.

    `9917e0` recreates the node vector before ID5. The selected observation
    begins only after that setup, at bulk entry, so pre-load scratch forces
    cannot influence the captured input vector.
    """
    if (before.get("pid") != pid or before.get("source_sha256") != EXE_SHA or
            before.get("tgm_sha256") != PROBE_SHA or
            (before.get("nodes"), before.get("layers"), before.get("sections")) !=
            (NODES, LAYERS, SECTIONS) or len(before.get("profile", [])) != NODES):
        raise ValueError("Sport bulk process/source/geometry identity")
    if before.get("step_counter") != 0xffffffff or any(before["ui_flags"].values()):
        raise ValueError("Require idle virgin QSA")
    scheduler = before["automatic_scheduler"]
    if (not scheduler["adaptive_history_stable"] or
            scheduler["before"]["adaptive_history"] != {
                "previous_mean": 0.0, "previous_previous_mean": 0.0,
                "reference_mean": 0.0, "counter": 0, "stagnant_samples": 0} or
            scheduler["after"]["adaptive_history"] !=
            scheduler["before"]["adaptive_history"]):
        raise ValueError("Require zero stable adaptive history")
    states = before["states"]
    if len(states) != STATE_COUNT or any(
            any(value != 0.0 for value in (*state["velocity"],
                                            *state["previous_force"]))
            for state in states):
        raise ValueError("Require virgin velocity and prior force")


def _decode_packet(meta: dict, raw: bytes, before: dict, name: str) -> dict:
    if (meta.get("kind") != "bulk_history_packet" or meta.get("name") != name or
            meta.get("test_id") != 5 or meta.get("step") != STEP or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            meta.get("total_bytes") != len(raw) or meta.get("sha256") != digest(raw)):
        raise ValueError(f"Bulk history packet identity/digest: {name}")
    if not isinstance(meta.get("address"), str) or not isinstance(meta.get("thread"), int):
        raise ValueError(f"Bulk history packet address/thread: {name}")
    if name in ("pre", "post"):
        if len(raw) != 0x2a0 + STATE_BYTES:
            raise ValueError("Bulk state packet length")
        qsa = raw[:0x2a0]
        if (qsa[0] != 0 or qsa[0x40] != 1 or
                struct.unpack_from("<II", qsa, 0x118) != (LAYERS, SECTIONS) or
                struct.unpack_from("<I", qsa, 0x258)[0] != 5 or
                struct.unpack_from("<I", qsa, 4)[0] != STEP):
            raise ValueError("Bulk state QSA mode/dimensions/counter")
        if (struct.unpack_from("<d", qsa, 0x48)[0],
                *struct.unpack_from("<2d", qsa, 0x60)) != (
                    AXES["GaugePressure"] + 101325., AXES["CarcassTemperature"], 0.):
            raise ValueError("Bulk state operating point")
        return {"name": name, "sha256": digest(raw), "states_sha256": digest(raw[0x2a0:]),
                "nodes": STATE_COUNT, "bytes": len(raw)}
    if name == "groups":
        if len(raw) != CELL_COUNT * 8:
            raise ValueError("Bulk group pointer length")
    else:
        i = int(name.split("-")[1])
        cells = min(CHUNK_CELLS, CELL_COUNT - i * CHUNK_CELLS)
        if len(raw) != cells * CELL_SIZE:
            raise ValueError("Bulk cell chunk length")
    return {"name": name, "sha256": digest(raw), "bytes": len(raw)}


def validate_packets(out: Path, before: dict) -> dict:
    out = Path(out)
    packets = []
    thread = cells_begin = state_begin = None
    group_meta = None
    for name in EXPECTED:
        meta = json.loads((out / f"{name}-ranges.json").read_text(encoding="utf-8"))
        raw = (out / f"{name}.bin").read_bytes()
        packet = _decode_packet(meta, raw, before, name)
        if thread is None:
            thread, cells_begin, state_begin = (meta["thread"], meta["cells_begin"],
                                                meta["state_begin"])
        if (meta["thread"], meta["cells_begin"], meta["state_begin"]) != (
                thread, cells_begin, state_begin):
            raise ValueError("Bulk packet thread/allocation changed")
        if name == "groups":
            group_meta = meta
        if name.startswith("cells-"):
            i = int(name.split("-")[1])
            if int(meta["address"], 16) != int(cells_begin, 16) + i*CHUNK_CELLS*CELL_SIZE:
                raise ValueError("Bulk cell chunk address/order")
        packets.append(packet)
    if thread <= 0 or not group_meta or len(group_meta.get("group_counts", [])) != 8:
        raise ValueError("Bulk thread/group metadata")
    counts = group_meta["group_counts"]
    if tuple(counts) != COLOR_COUNTS:
        raise ValueError("Bulk eight-color partition")
    raw_groups = (out / "groups.bin").read_bytes()
    begin = int(cells_begin, 16)
    addresses = struct.unpack(f"<{CELL_COUNT}Q", raw_groups)
    if sorted(addresses) != [begin + i*CELL_SIZE for i in range(CELL_COUNT)]:
        raise ValueError("Bulk color lists must cover each cell exactly once")
    pre = (out / "pre.bin").read_bytes()[0x2a0:]
    post = (out / "post.bin").read_bytes()[0x2a0:]
    changed = sum(pre[i:i+24] != post[i:i+24] for i in range(0, STATE_BYTES, 0xb0))
    return {"step": STEP, "thread": thread, "cells_begin": cells_begin,
            "state_begin": state_begin, "cell_count": CELL_COUNT,
            "group_counts": counts, "force_changed_nodes": changed,
            "packets": packets}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 1800,
                  max_steps: int = 1000) -> Path:
    if out.exists() or not 1 <= timeout <= 7200 or not STEP < max_steps <= 5000:
        raise ValueError("Fresh output and bounded timeout/steps required")
    tgm, out = Path(tgm), Path(out)
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    expected_history = {"previous_mean": 0.0, "previous_previous_mean": 0.0,
                        "reference_mean": 0.0, "counter": 0, "stagnant_samples": 0}
    scheduler = before["automatic_scheduler"]
    if (scheduler["before"]["adaptive_history"] != expected_history or
            scheduler["after"]["adaptive_history"] != expected_history):
        raise ValueError("Require virgin scheduler")
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if template.count("const cfg=CONFIG") != 1:
        raise ValueError("Bulk hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "layers": LAYERS, "sections": SECTIONS, "axes": [
               AXES["GaugePressure"], AXES["CarcassTemperature"],
               AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "target_step": STEP, "max_steps": max_steps}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    bridge = Path(__file__).with_name("capture_rf2_sport_patch_bulk_history_bridge.mjs")
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "max_steps": max_steps, "timeout": timeout}
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observation = validate_packets(out, before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during bulk capture")
    save_json(out / "observation.json", observation)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact), "step": STEP,
              "packet_sha256": {p["name"]: p["sha256"] for p in observation["packets"]}})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--max-steps", type=int, default=1000)
    args = parser.parse_args()
    print(capture_probe(args.pid, args.tgm, args.out,
                        timeout=args.timeout, max_steps=args.max_steps))


if __name__ == "__main__":
    main()
