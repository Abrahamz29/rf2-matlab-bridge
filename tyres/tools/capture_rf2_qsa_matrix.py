"""Opt-in one-shot native QSA matrix capture at completed structural case 4.

Requires an earlier exact idle R1 identity snapshot from the same process.
Importing this module never attaches to a process. Arm during an automated
run, then wait for the next completed case-4 return of ModMode 0x99f260.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess

SOURCE_SHA = "0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460"
TGM_SHA = "df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1"
R1_STRUCTURAL_TEST_LIMIT = 5 * 5 * 3 * 4  # cases * pressure * temperature * rotation
LABELS = ("qsa_matrix_header", "total_mass", "states", "profile", "lookup_record",
          "previous_mean", "previous_previous_mean", "reference_mean", "counter", "stagnant_samples")
MAX_PACKET = 5_300_000


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save_json(path: Path, value: object) -> None:
    if path.exists():
        raise FileExistsError(path)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("x", encoding="utf-8") as out:
        json.dump(value, out, indent=2, allow_nan=False)
        out.write("\n")
    temporary.rename(path)


def decode_packet(meta: dict, raw: bytes, identity: dict) -> dict:
    """Validate a single same-return packet; return a compact observation."""
    if meta.get("kind") != "matrix" or len(raw) > MAX_PACKET or len(raw) != meta.get("total_bytes") or digest(raw) != meta.get("sha256"):
        raise ValueError("Matrix packet kind/hash/budget")
    test_id = meta.get("test_id")
    if type(test_id) is not int or test_id < 4 or test_id % 5 != 4 or meta.get("grid_index") != test_id // 5:
        raise ValueError("Completed structural case-4 identity")
    axes = meta.get("axis_counts")
    if not isinstance(axes, list) or len(axes) != 3 or any(type(x) is not int or not 1 <= x <= 64 for x in axes) or test_id >= 5 * math.prod(axes):
        raise ValueError("QSA axis grid/test bound")
    qsa, controller = int(identity["qsa"], 16), int(identity["controller"], 16)
    if meta.get("qsa") != hex(qsa) or meta.get("controller") != hex(controller) or type(meta.get("thread")) is not int:
        raise ValueError("QSA/controller/thread identity")
    n, layers, sections = (identity[k] for k in ("nodes", "layers", "sections"))
    count, stride = n * layers * sections, (24 + 4 * n) * 8
    if [item.get("label") for item in meta.get("ranges", [])] != list(LABELS):
        raise ValueError("Matrix packet range labels")
    spans = {}
    offset = 0
    for item in meta["ranges"]:
        address, size = int(item["address"], 16), item["size"]
        if type(size) is not int or size <= 0 or item["offset"] != offset or offset + size > len(raw) or address < 0x10000:
            raise ValueError("Matrix packet range")
        spans[item["label"]] = (address, raw[offset:offset + size])
        offset += size
    if offset != len(raw):
        raise ValueError("Trailing matrix bytes")
    header_addr, header = spans["qsa_matrix_header"]
    if header_addr != qsa or len(header) != 0x3d8 or struct.unpack_from("<I", header, 0x258)[0] != test_id:
        raise ValueError("Matrix header/case")
    if header[0] != 0 or header[0x40] != 1 or struct.unpack_from("<II", header, 0x118) != (layers, sections):
        raise ValueError("Full-state fixed-pressure dimensions")
    state_begin, state_end = struct.unpack_from("<QQ", header, 0x150)
    profile_begin, profile_end = struct.unpack_from("<QQ", header, 0x100)
    if spans["states"][0] != state_begin or state_end - state_begin != count * 0xb0 or len(spans["states"][1]) != count * 0xb0:
        raise ValueError("State-vector bound")
    if spans["profile"][0] != profile_begin or profile_end - profile_begin != n * 0x2d0 or len(spans["profile"][1]) != n * 0x2d0:
        raise ValueError("Profile-vector bound")
    for i, expected in enumerate(identity["profile"]):
        if struct.unpack_from("<3d", spans["profile"][1], i * 0x2d0) != tuple(expected["outer"]):
            raise ValueError("R1 source profile changed")
    record_addr, record = spans["lookup_record"]
    lookup_base = int(meta["lookup_base"], 16)
    if len(record) != stride or record_addr != lookup_base + (test_id // 5) * stride or meta.get("record") != hex(record_addr):
        raise ValueError("Lookup record bound/index")
    mass_addr, mass_data = spans["total_mass"]
    if mass_addr != qsa + 0xa88 or len(mass_data) != 8:
        raise ValueError("Total-mass range")
    mass = struct.unpack("<d", mass_data)[0]
    if not math.isfinite(mass) or mass <= 0:
        raise ValueError("Total mass")
    matrix = struct.unpack_from("<36d", header, 0x2b8)
    inverse12 = struct.unpack_from("<12d", record, 12 * 8)
    baseline = struct.unpack_from("<2d", record, 3 * 8)
    if not all(map(math.isfinite, (*matrix, *inverse12, *baseline))):
        raise ValueError("Non-finite matrix/record")
    return {"test_id": test_id, "grid_index": test_id // 5, "axis_counts": axes, "thread": meta["thread"],
            "pressure_pa": struct.unpack_from("<d", header, 0x48)[0],
            "temperature_k": struct.unpack_from("<d", header, 0x60)[0],
            "angular_speed_rad_s": struct.unpack_from("<d", header, 0x68)[0],
            "mass_kg": mass, "nodes": count, "matrix_row_major": matrix,
            "stored_inverse12": inverse12, "baseline_x_rx": baseline,
            "raw_sha256": digest(raw), "scope": "Completed native case-4 onLeave; one matrix/record/state epoch"}


def prepare(identity_path: Path, tgm: Path, pid: int, out: Path, timeout: int) -> Path:
    if out.exists() or not 1 <= timeout <= 7200:
        raise ValueError("Fresh output and timeout 1..7200 required")
    identity = json.loads(identity_path.read_text(encoding="utf-8"))
    if identity.get("pid") != pid or identity.get("source_sha256") != SOURCE_SHA or identity.get("tgm_sha256") != TGM_SHA or digest(tgm.read_bytes()) != TGM_SHA:
        raise ValueError("Exact same-process ModMode/R1 identity required")
    source = Path(identity["source"])
    if digest(source.read_bytes()) != SOURCE_SHA or identity["nodes"] != 69 or identity["layers"] != 2 or identity["sections"] != 210 or len(identity["profile"]) != 69:
        raise ValueError("Binary/profile/dimension identity changed")
    cfg = dict(base=identity["loaded_image_base"], qsa=identity["qsa"], controller=identity["controller"],
               nodes=69, layers=2, sections=210, structural_test_limit=R1_STRUCTURAL_TEST_LIMIT,
               outer_profile=[item["outer"] for item in identity["profile"]])
    source_js = Path(__file__).with_suffix(".js").read_text(encoding="utf-8").replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    binding = Path("C:/Users/Victor/.local/share/rea-tools/node_modules/frida/build/src/frida.js")
    if not binding.is_file():
        raise FileNotFoundError("Existing Frida binding required")
    out.mkdir(parents=True)
    save_json(out / "identity.json", {k: identity[k] for k in ("pid", "source", "source_sha256", "loaded_image_base", "controller", "qsa", "tgm", "tgm_sha256", "nodes", "layers", "sections")})
    request = dict(pid=pid, script=source_js, out=str(out.resolve()), qsa=identity["qsa"], controller=identity["controller"], timeout=timeout)
    bridge = Path(__file__).with_name("capture_rf2_qsa_matrix_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    meta = json.loads((out / "matrix-ranges.json").read_text(encoding="utf-8"))
    result = decode_packet(meta, (out / "matrix.bin").read_bytes(), identity)
    if digest(tgm.read_bytes()) != TGM_SHA or digest(source.read_bytes()) != SOURCE_SHA:
        raise ValueError("Source/TGM changed during capture")
    save_json(out / "observation.json", result)
    save_json(out / "manifest.json", {"source_sha256": SOURCE_SHA, "tgm_sha256": TGM_SHA, "pid": pid,
             "script_sha256": digest(source_js.encode()), "observation": result,
             "limitations": ["One completed operating point only", "No offline matrix parity inferred", "Instrumentation changes timing"]})
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=7200)
    args = parser.parse_args()
    print(prepare(args.identity, args.tgm, args.pid, args.out, args.timeout))


if __name__ == "__main__":
    main()
