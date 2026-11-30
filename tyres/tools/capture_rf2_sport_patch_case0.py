"""Opt-in, bounded same-epoch Sport225 PatchV1 first-case recorder.

Requires a fresh loaded one-point legacy Sport TGM and successful native test
14. It observes ten completed contact records and the resulting working D
vector at the same 99f260 return; it never starts or controls tTool.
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


SECTIONS = 122
TEST_ID = 14
SAMPLE_BYTES = NODES * 13 * 0x20
D_BYTES = NODES * 12 * 13 * 4
EXPECTED_LABELS = (["qsa_test_controls", "qsa_contact_controls", "qsa_d_vector", "profile"] +
                   [label for test in range(10)
                    for label in (f"record_header_{test}", f"record_samples_{test}")] +
                   ["patch_d"])
EXPECTED_SIZES = ([0x40, 0x28, 0x18, NODES * 0x2d0] +
                  [size for _ in range(10) for size in (0xb8, SAMPLE_BYTES)] +
                  [D_BYTES])


def decode_packet(meta: dict, raw: bytes, before: dict) -> dict:
    if (meta.get("kind") != "patch" or meta.get("test_id") != TEST_ID or
            meta.get("case_index") != 0 or meta.get("nodes") != NODES or
            meta.get("sections") != SECTIONS or meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            meta.get("total_bytes") != len(raw) or meta.get("sha256") != digest(raw)):
        raise ValueError("Patch packet identity/digest")
    rows = meta.get("ranges", [])
    if len(rows) != len(EXPECTED_LABELS):
        raise ValueError("Patch range count")
    payloads = {}
    offset = 0
    for row, label, size in zip(rows, EXPECTED_LABELS, EXPECTED_SIZES):
        if (row.get("label") != label or row.get("offset") != offset or
                row.get("size") != size or not isinstance(row.get("address"), str)):
            raise ValueError(f"Patch range {label}")
        payloads[label] = raw[offset:offset + size]
        offset += size
    if offset != len(raw):
        raise ValueError("Patch packet length")
    test = payloads["qsa_test_controls"]
    pressure = struct.unpack_from("<d", test, 0x18)[0]
    temp, omega = struct.unpack_from("<2d", test, 0x30)
    if (pressure, temp, omega) != (AXES["GaugePressure"] + 101325.0,
                                   AXES["CarcassTemperature"], 0.0):
        raise ValueError("Wrong patch operating point")
    step = struct.unpack_from("<d", payloads["qsa_contact_controls"], 0x18)[0]
    if not math.isfinite(step) or step <= 0.0:
        raise ValueError("Patch deflection step")
    samples = []
    for i in range(10):
        header = payloads[f"record_header_{i}"]
        if header[0x80] != 1:
            raise ValueError("Incomplete contact test record")
        data = payloads[f"record_samples_{i}"]
        values = struct.unpack("<" + "d" * (NODES * 13 * 4), data)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Nonfinite contact sample")
        samples.append(digest(data))
    d_values = struct.unpack("<" + "f" * (NODES * 12 * 13), payloads["patch_d"])
    if not all(math.isfinite(value) for value in d_values):
        raise ValueError("Nonfinite PatchV1 D")
    return {"test_id": TEST_ID, "case_index": 0, "operating_point":
            {"pressure_pa": pressure, "temperature_k": temp,
             "angular_speed_rad_s": omega}, "deflection_step_m": step,
            "sample_records": 10, "profile_nodes": NODES, "circumferential_samples": 13,
            "source_sample_sha256": samples, "d_float32_count": len(d_values),
            "d_sha256": digest(payloads["patch_d"]), "raw_sha256": digest(raw),
            "limitation": "One same-epoch completed first patch case; source contact tests are observed, not generated from TGM."}


def capture_probe(pid: int, tgm: Path, out: Path, *, timeout: int = 7200) -> Path:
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
        raise ValueError("Require exact virgin scheduler")
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if template.count("const cfg=CONFIG") != 1:
        raise ValueError("Patch native hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "sections": SECTIONS,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex(),
           "outer_profile": [item["outer"] for item in before["profile"]]}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_sport_patch_case0_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    meta = json.loads((out / "patch-ranges.json").read_text(encoding="utf-8"))
    observation = decode_packet(meta, (out / "patch.bin").read_bytes(), before)
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during PatchV1 capture")
    save_json(out / "observation.json", observation)
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact), "observation": observation})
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
