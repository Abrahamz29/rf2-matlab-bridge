"""Capture bounded native bulk records around the first virgin R1 Fy step.

This is an opt-in live recorder. Importing this module never attaches to tTool.
The capture contains only selected cells and the three existing force stages.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import subprocess

from capture_rf2_fy_force_stages import (
    SOURCE_SHA, TGM_SHA, PROLOGUES, STATE_BYTES, STATE_COUNT,
    decode_packet as decode_force_packet, digest, save_json, validate_idle,
)

CELL_STRIDE = 0xBF8
CELL_COUNT = 210 * 68
CELL_INDICES = tuple(sorted({0, 34, CELL_COUNT - 1} | {
    section * 68 + node
    for section in (28, 29, 30)
    for node in (0, 1, 66, 67)
}))
PHASES = ("entry", "post_bulk", "final")
MAX_PACKET = 5_400_000


def split_packet(meta: dict, raw: bytes, before: dict, phase: str) -> tuple[dict, dict]:
    """Validate all ranges, then reuse the established force-stage decoder."""
    if (meta.get("kind") != "stage" or meta.get("phase") != phase or
            meta.get("target_step") != 1 or meta.get("sha256") != digest(raw) or
            len(raw) != meta.get("total_bytes") or len(raw) > MAX_PACKET):
        raise ValueError("Bulk stage identity/hash/size")
    expected = ["qsa_header", "states", "total_mass"]
    if phase == "entry":
        expected.append("profile")
    if phase != "final":
        expected += [f"bulk_{i}" for i in CELL_INDICES]
    ranges = meta.get("ranges", [])
    if [item.get("label") for item in ranges] != expected:
        raise ValueError("Bulk stage range labels/order")
    offset = 0
    cells = []
    force_ranges = []
    force_raw = bytearray()
    for item in ranges:
        size = item.get("size")
        if type(size) is not int or size <= 0 or item.get("offset") != offset or offset + size > len(raw):
            raise ValueError("Bulk stage range bounds")
        fragment = raw[offset:offset + size]
        if item["label"].startswith("bulk_"):
            if size != CELL_STRIDE:
                raise ValueError("Bulk cell size")
            cells.append((int(item["label"][5:]), int(item["address"], 16), fragment))
        else:
            force_ranges.append({**item, "offset": len(force_raw)})
            force_raw.extend(fragment)
        offset += size
    if offset != len(raw):
        raise ValueError("Bulk stage trailing bytes")
    if not force_ranges or int(force_ranges[0]["address"], 16) != int(before["qsa"], 16):
        raise ValueError("Bulk QSA object changed")
    header = bytes(force_raw[:0x2A0])
    state_start, state_end = struct.unpack_from("<QQ", header, 0x150)
    if state_end - state_start != STATE_BYTES:
        raise ValueError("Bulk state allocation changed")
    bulk_start, bulk_end = struct.unpack_from("<QQ", header, 0x168)
    if bulk_end - bulk_start != CELL_COUNT * CELL_STRIDE:
        raise ValueError("Bulk vector count changed")
    decoded_cells = []
    for index, address, data in cells:
        if address != bulk_start + index * CELL_STRIDE:
            raise ValueError("Bulk cell address/index mismatch")
        pointers = struct.unpack_from("<8Q", data)
        if len(set(pointers)) != 8 or any(
                p < state_start or p >= state_end or (p - state_start) % 0xB0
                for p in pointers):
            raise ValueError("Bulk cell state pointer")
        decoded_cells.append({
            "index": index,
            "state_indices": [(p - state_start) // 0xB0 for p in pointers],
            "raw_sha256": digest(data),
            "rotation_sha256": digest(b"".join(
                data[0x108 + j * 0x118:0x108 + j * 0x118 + 9 * 8]
                for j in range(10))),
        })
    subset_meta = {**meta, "ranges": force_ranges,
                   "total_bytes": len(force_raw), "sha256": digest(force_raw)}
    force = decode_force_packet(subset_meta, bytes(force_raw), before, 1)
    return force, {"phase": phase, "bulk_vector": hex(bulk_start),
                   "cells": decoded_cells, "raw_sha256": meta["sha256"]}


def validate_directory(out: Path, before: dict) -> dict:
    completion = json.loads((out / "completion.json").read_text(encoding="utf-8"))
    if completion.get("kind") != "complete" or completion.get("target_step") != 1 or completion.get("qsa") != before["qsa"]:
        raise ValueError("Incomplete first-step bulk capture")
    forces, bulk = [], []
    for phase in PHASES:
        meta = json.loads((out / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        force, cells = split_packet(meta, (out / f"{phase}.bin").read_bytes(), before, phase)
        forces.append(force)
        if phase != "final":
            bulk.append(cells)
    if len({force["thread"] for force in forces}) != 1 or completion.get("thread") != forces[0]["thread"]:
        raise ValueError("Bulk stage thread changed")
    if len({force["state_begin"] for force in forces}) != 1 or len({force["profile_begin"] for force in forces}) != 1:
        raise ValueError("Bulk stage allocation changed")
    if bulk[0]["bulk_vector"] != bulk[1]["bulk_vector"] or [c["state_indices"] for c in bulk[0]["cells"]] != [c["state_indices"] for c in bulk[1]["cells"]]:
        raise ValueError("Bulk topology changed during first step")
    return {"target_step": 1, "force_stages": forces, "bulk_stages": bulk,
            "scope": "Selected native prepared cells, first virgin Fy force step only"}


def run(pid: int, tgm: Path, out: Path, *, timeout: int = 1800) -> Path:
    if not 1 <= timeout <= 7200 or out.exists() or digest(tgm.read_bytes()) != TGM_SHA:
        raise ValueError("Fresh output, exact R1 TGM and timeout 1..7200 required")
    from capture_rf2_qsa_snapshot import capture
    before = capture(pid, tgm)
    validate_idle(before)
    if digest(Path(before["source"]).read_bytes()) != SOURCE_SHA:
        raise ValueError("Source changed before attach")
    cfg = dict(base=before["loaded_image_base"], qsa=before["qsa"],
               controller=before["controller"], target_step=1,
               state_count=STATE_COUNT, cell_indices=CELL_INDICES,
               outer_profile=[p["outer"] for p in before["profile"]],
               prologues=PROLOGUES)
    source = Path(__file__).with_suffix(".js").read_text(encoding="utf-8").replace(
        "const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    bridge = Path(__file__).with_name("capture_rf2_fy_bulk_seed_bridge.mjs")
    request = dict(pid=pid, script=source, out=str(out.resolve()),
                   qsa=before["qsa"], controller=before["controller"],
                   target_step=1, cell_indices=CELL_INDICES, timeout=timeout)
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    result = validate_directory(out, before)
    if digest(tgm.read_bytes()) != TGM_SHA or digest(Path(before["source"]).read_bytes()) != SOURCE_SHA:
        raise ValueError("Source/TGM changed during capture")
    save_json(out / "observation.json", result)
    save_json(out / "manifest.json", dict(source_sha256=SOURCE_SHA, tgm_sha256=TGM_SHA,
              script_sha256=digest(source.encode()), pid=pid,
              cell_indices=CELL_INDICES, observation=result,
              limitations=["Frida changes timing", "Selected cells do not establish complete bulk parity",
                           "Native first step is not a converged QSA matrix"]))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=1800)
    args = parser.parse_args()
    print(run(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
