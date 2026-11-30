"""Capture the successful full-state Fy (structural Case 3) return.

Arm against a fresh, idle Sport225 one-point tTool process. The generic QSA
packet hook is narrowed in memory from Case 4 to Case 3; this module neither
attaches nor starts tTool on import. The returned packet supplies the missing
solved Fy state for an independent compliance-row observer check.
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
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from capture_rf2_qsa_matrix import SOURCE_SHA, LABELS, digest, save_json
from capture_rf2_qsa_snapshot import capture
from capture_rf2_sport_qsa_matrix_probe import (
    AXES, NODES, LAYERS, SECTIONS, PROBE_SHA, probe_record, sport_script,
)
from capture_rf2_sport_patch_rotation_refresh import validate_bulk_idle
from tyres.reconstruction.qsa_convergence import completion_metric

STATE_COUNT = NODES * LAYERS * SECTIONS
STATE_BYTES = STATE_COUNT * 0xB0
PROFILE_BYTES = NODES * 0x2D0
RECORD_BYTES = (24 + 4 * NODES) * 8
PACKET_BYTES = 0x3D8 + 8 + STATE_BYTES + PROFILE_BYTES + RECORD_BYTES + 32
FILTER = "if(id%5!==4||id>=cfg.structural_test_limit)return;"


def case3_script(before: dict, compact: bytes) -> str:
    script = sport_script(before, compact)
    if script.count(FILTER) != 1:
        raise ValueError("Generic QSA case filter changed")
    return script.replace(FILTER, "if(id!==3||id>=cfg.structural_test_limit)return;", 1)


def decode_case3(meta: dict, raw: bytes, before: dict) -> dict:
    if (meta.get("kind") != "matrix" or meta.get("test_id") != 3 or
            meta.get("grid_index") != 0 or meta.get("axis_counts") != [1, 1, 1] or
            meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            type(meta.get("thread")) is not int or
            meta.get("total_bytes") != PACKET_BYTES or len(raw) != PACKET_BYTES or
            meta.get("sha256") != digest(raw)):
        raise ValueError("Case-3 packet identity/hash/length")
    spans = {}
    cursor = 0
    rows = meta.get("ranges")
    if not isinstance(rows, list) or [r.get("label") for r in rows] != list(LABELS):
        raise ValueError("Case-3 packet ranges")
    for row in rows:
        size = row.get("size")
        if (type(size) is not int or size < 1 or row.get("offset") != cursor or
                cursor + size > len(raw)):
            raise ValueError("Case-3 packet range coverage")
        address = int(row["address"], 16)
        if not 0x10000 <= address < 0x800000000000 - size:
            raise ValueError("Case-3 packet range address")
        spans[row["label"]] = (address, raw[cursor:cursor + size])
        cursor += size
    if cursor != len(raw):
        raise ValueError("Case-3 trailing packet bytes")
    base = int(before["loaded_image_base"], 16)
    qsa = int(before["qsa"], 16)
    header_address, header = spans["qsa_matrix_header"]
    if (header_address != qsa or len(header) != 0x3D8 or header[0] != 0 or
            header[0x40] != 1 or struct.unpack_from("<II", header, 0x118) !=
            (LAYERS, SECTIONS) or struct.unpack_from("<I", header, 0x258)[0] != 3 or
            struct.unpack_from("<d", header, 0x48)[0] !=
            AXES["GaugePressure"] + 101325.0 or
            struct.unpack_from("<d", header, 0x60)[0] != AXES["CarcassTemperature"] or
            struct.unpack_from("<d", header, 0x68)[0] != 0.0 or
            struct.unpack_from("<3d", header, 0xc8) !=
            (0., before["total_mass"] * 40., 0.) or
            struct.unpack_from("<3d", header, 0xe0) != (0., 0., 0.)):
        raise ValueError("Case-3 full-state Fy condition")
    step = struct.unpack_from("<I", header, 4)[0]
    if not 99 <= step <= 999999 or (step + 1) % 100:
        raise ValueError("Case-3 successful block step")
    state_begin, state_end = struct.unpack_from("<QQ", header, 0x150)
    profile_begin, profile_end = struct.unpack_from("<QQ", header, 0x100)
    state_addr, states = spans["states"]
    profile_addr, profile = spans["profile"]
    if (state_addr != state_begin or state_end - state_begin != STATE_BYTES or
            len(states) != STATE_BYTES or profile_addr != profile_begin or
            profile_end - profile_begin != PROFILE_BYTES or
            len(profile) != PROFILE_BYTES):
        raise ValueError("Case-3 state/profile allocation")
    for i, item in enumerate(before["profile"]):
        if struct.unpack_from("<3d", profile, i * 0x2D0) != tuple(item["outer"]):
            raise ValueError("Case-3 source profile")
    mass_addr, mass_raw = spans["total_mass"]
    mass = struct.unpack("<d", mass_raw)[0]
    if (mass_addr != qsa + 0xA88 or len(mass_raw) != 8 or
            not math.isfinite(mass) or mass != before["total_mass"]):
        raise ValueError("Case-3 total mass")
    lookup_base = int(meta["lookup_base"], 16)
    record_addr, record = spans["lookup_record"]
    if (record_addr != lookup_base or meta.get("record") != hex(record_addr) or
            len(record) != RECORD_BYTES):
        raise ValueError("Case-3 lookup allocation")
    for label, rva, size in (
            ("previous_mean", 0x4D1BFB0, 8),
            ("previous_previous_mean", 0x4D1BFB8, 8),
            ("reference_mean", 0x4D1BFC0, 8),
            ("counter", 0x4D1BFC8, 4),
            ("stagnant_samples", 0x4D1BFD0, 4)):
        address, data = spans[label]
        if address != base + rva or len(data) != size:
            raise ValueError("Case-3 scheduler address")
    counter = struct.unpack("<I", spans["counter"][1])[0]
    if counter < step + 1 or counter % 4:
        raise ValueError("Case-3 scheduler counter")
    forces = tuple(struct.unpack_from("<3d", states, i * 0xB0)
                   for i in range(STATE_COUNT))
    metric = completion_metric(forces, total_mass=mass,
                               full_state_count=STATE_COUNT,
                               section_count=SECTIONS, axisymmetric=False)
    if not metric.complete:
        raise ValueError("Case-3 returned without measured convergence")
    return {"status": "captured", "test_id": 3, "step": step,
            "completed_steps": step + 1, "global_counter": counter,
            "state_sha256": digest(states), "profile_sha256": digest(profile),
            "lookup_record_sha256": digest(record), "packet_sha256": digest(raw),
            "mass_kg": mass, "convergence_error_n": metric.combined_error,
            "convergence_threshold_n": metric.threshold,
            "scope": "One successful native Case-3 return; solved state, not independent source dynamics"}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
    if out.exists() or not 1 <= timeout <= 7200 or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Fresh output, bounded timeout, exact Sport225 TGM required")
    compact = probe_record(tgm)
    before = capture(pid, tgm)
    validate_bulk_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != SOURCE_SHA:
        raise ValueError("Installed ModMode executable changed")
    script = case3_script(before, compact)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "expected_test_id": 3, "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_qsa_matrix_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    meta = json.loads((out / "matrix-ranges.json").read_text(encoding="utf-8"))
    result = decode_case3(meta, (out / "matrix.bin").read_bytes(), before)
    if digest(source.read_bytes()) != SOURCE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during Case-3 capture")
    save_json(out / "observation.json", result)
    save_json(out / "manifest.json", {"source_sha256": SOURCE_SHA,
              "tgm_sha256": PROBE_SHA, "compact_sha256": digest(compact),
              "script_sha256": digest(script.encode()),
              "case3_packet_sha256": result["packet_sha256"],
              "scope": result["scope"]})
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
