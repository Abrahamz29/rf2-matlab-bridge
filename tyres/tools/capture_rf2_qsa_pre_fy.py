"""Capture the completed native Mx reduction before the difficult Fy case.

This is a diagnostic intermediate 6x6 matrix, not the final five-case matrix.
The script attaches read-only to a fresh one-point R1 tTool instance and waits
for a successful structural test 2 return. It never starts the solver.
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
from capture_rf2_qsa_matrix import LABELS, MAX_PACKET, SOURCE_SHA, digest, save_json
from capture_rf2_qsa_matrix_probe import PROBE_SHA, config, validate_idle, validate_probe
from capture_rf2_qsa_snapshot import capture
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.qsa_compliance import invert_compliance


def pre_fy_script(before: dict) -> str:
    source = Path(__file__).with_name("capture_rf2_qsa_matrix.js").read_text(encoding="utf-8")
    selector = "if(id%5!==4||id>=cfg.structural_test_limit)return;"
    if source.count("const cfg=CONFIG") != 1 or source.count(selector) != 1:
        raise ValueError("Matrix hook template changed")
    full_state_gate = "qsa.readU8()!==0"
    if source.count(full_state_gate) != 1:
        raise ValueError("Matrix hook mode gate changed")
    return (source.replace("const cfg=CONFIG", "const cfg=" + json.dumps(config(before)), 1)
            .replace(selector, "if(id!==2||id>=cfg.structural_test_limit)return;", 1)
            .replace(full_state_gate, "qsa.readU8()!==1", 1))


def decode_pre_fy(meta: dict, raw: bytes, before: dict) -> dict:
    if (meta.get("kind") != "matrix" or meta.get("test_id") != 2 or
            meta.get("grid_index") != 0 or meta.get("axis_counts") != [1, 1, 1] or
            len(raw) > MAX_PACKET or len(raw) != meta.get("total_bytes") or
            digest(raw) != meta.get("sha256")):
        raise ValueError("Completed case-2 packet identity/hash/budget")
    if (meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            type(meta.get("thread")) is not int):
        raise ValueError("QSA/controller/thread identity")
    ranges = meta.get("ranges")
    if not isinstance(ranges, list) or [r.get("label") for r in ranges] != list(LABELS):
        raise ValueError("Packet range labels")
    spans = {}
    cursor = 0
    for row in ranges:
        size = row.get("size")
        if (type(size) is not int or size <= 0 or row.get("offset") != cursor or
                cursor + size > len(raw) or int(row["address"], 16) < 0x10000):
            raise ValueError("Packet range bound")
        spans[row["label"]] = (int(row["address"], 16), raw[cursor:cursor + size])
        cursor += size
    if cursor != len(raw):
        raise ValueError("Packet trailing bytes")
    qsa = int(before["qsa"], 16)
    header_addr, header = spans["qsa_matrix_header"]
    nodes, layers, sections = (before[k] for k in ("nodes", "layers", "sections"))
    if (header_addr != qsa or len(header) != 0x3d8 or
            struct.unpack_from("<I", header, 0x258)[0] != 2 or
            struct.unpack_from("<II", header, 0x118) != (layers, sections) or
            header[0] != 1 or header[0x40] != 1):
        raise ValueError("Case-2 QSA header/dimensions")
    state_begin, state_end = struct.unpack_from("<QQ", header, 0x150)
    profile_begin, profile_end = struct.unpack_from("<QQ", header, 0x100)
    if (spans["states"][0] != state_begin or state_end - state_begin != nodes * layers * sections * 0xb0 or
            len(spans["states"][1]) != nodes * layers * sections * 0xb0 or
            spans["profile"][0] != profile_begin or profile_end - profile_begin != nodes * 0x2d0 or
            len(spans["profile"][1]) != nodes * 0x2d0):
        raise ValueError("State/profile vector bounds")
    for i, expected in enumerate(before["profile"]):
        if struct.unpack_from("<3d", spans["profile"][1], i * 0x2d0) != tuple(expected["outer"]):
            raise ValueError("Source profile changed")
    record_addr, record = spans["lookup_record"]
    lookup_base = int(meta["lookup_base"], 16)
    if (record_addr != lookup_base or meta.get("record") != hex(record_addr) or
            len(record) != (24 + 4 * nodes) * 8):
        raise ValueError("One-point lookup record bound")
    mass_addr, mass_raw = spans["total_mass"]
    if mass_addr != qsa + 0xa88 or len(mass_raw) != 8:
        raise ValueError("Mass address")
    mass = struct.unpack("<d", mass_raw)[0]
    condition = (struct.unpack_from("<d", header, 0x48)[0],
                 struct.unpack_from("<d", header, 0x60)[0],
                 struct.unpack_from("<d", header, 0x68)[0])
    if condition != (311325.0, 348.15, 0.0):
        raise ValueError("One-point native condition")
    matrix = struct.unpack_from("<36d", header, 0x2b8)
    stored = struct.unpack_from("<12d", record, 12 * 8)
    baseline = struct.unpack_from("<2d", record, 3 * 8)
    if (not math.isfinite(mass) or mass <= 0 or
            not all(math.isfinite(v) for v in (*matrix, *stored, *baseline))):
        raise ValueError("Nonfinite mass/matrix/record")
    changed = {0, 3, 18, 21}
    for index, value in enumerate(matrix):
        if index not in changed and value != float(index // 6 == index % 6):
            raise ValueError("Pre-Fy matrix contains unexpected values")
    reduction = invert_compliance([list(matrix[r * 6:(r + 1) * 6]) for r in range(6)])
    if reduction["status"] != "solved":
        raise ValueError("Pre-Fy matrix singular")
    predicted = reduction["header12_23"]
    return {
        "test_id": 2, "grid_index": 0, "axis_counts": [1, 1, 1],
        "thread": meta["thread"], "mass_kg": mass,
        "absolute_pressure_pa": condition[0],
        "gauge_pressure_pa": condition[0] - 101325.0,
        "temperature_k": condition[1],
        "angular_speed_rad_s": condition[2],
        "matrix_row_major": matrix, "stored_inverse12": stored,
        "baseline_x_rx": baseline,
        "predicted_inverse12": predicted,
        "max_inverse12_abs_difference": max(abs(a - b) for a, b in zip(stored, predicted)),
        "raw_sha256": digest(raw),
        "scope": "Successful native case-2 onLeave; intermediate Mx reduction only",
    }


def capture_pre_fy(pid: int, tgm: Path, out: Path, *, timeout: int = 900) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError("Fresh output and timeout 1..7200 required")
    validate_probe(tgm)
    before = capture(pid, tgm)
    validate_idle(before, pid)
    source = Path(before["source"])
    if digest(source.read_bytes()) != SOURCE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    script = pre_fy_script(before)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "expected_test_id": 2, "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_qsa_matrix_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    return decode_existing(out, tgm)


def decode_existing(out: Path, tgm: Path) -> Path:
    """Finalize a retained same-return packet after a decoder-only failure."""
    before = json.loads((out / "before.json").read_text(encoding="utf-8"))
    meta = json.loads((out / "matrix-ranges.json").read_text(encoding="utf-8"))
    result = decode_pre_fy(meta, (out / "matrix.bin").read_bytes(), before)
    source = Path(before["source"])
    if digest(source.read_bytes()) != SOURCE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source changed during capture")
    script = pre_fy_script(before)
    save_json(out / "observation.json", result)
    save_json(out / "manifest.json", {"source_sha256": SOURCE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "observation": result,
              "limitations": ["Only the intermediate matrix after Mx",
                              "Fy and My entries remain native reset values",
                              "No final 6x6 or generated lookup validation"]})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--decode-existing", action="store_true")
    args = parser.parse_args()
    print(decode_existing(args.out, args.tgm) if args.decode_existing else
          capture_pre_fy(args.pid, args.tgm, args.out, timeout=args.timeout))


if __name__ == "__main__":
    main()
