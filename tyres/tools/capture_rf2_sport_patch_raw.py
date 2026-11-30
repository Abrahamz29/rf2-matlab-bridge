"""Capture virgin Sport225 PatchV1 tests 5..14 before and after contact solve.

The prepared packet is taken after 9917e0 initialization and before stepping.
The raw packet is taken after the solved header/samples are written, before
case-0 area normalization and fallback. No simulator control is performed.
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
SAMPLE_BYTES = NODES * 13 * 0x20
OUTER_BYTES = NODES * 0xb0
PHASE_LABELS = ("qsa_controls", "qsa_contact_controls", "record_header",
                "record_samples") + tuple(f"outer_section_{i}" for i in range(13))
PHASE_SIZES = (0xc0, 0x28, 0xb8, SAMPLE_BYTES) + (OUTER_BYTES,) * 13
EXPECTED_LABELS = tuple(f"{phase}_{label}" for phase in ("pre", "post")
                        for label in PHASE_LABELS)
EXPECTED_SIZES = PHASE_SIZES * 2


def decode_test(meta: dict, raw: bytes, before: dict, test_id: int) -> dict:
    if (meta.get("kind") != "test" or meta.get("test_id") != test_id or
            meta.get("case_index") != 0 or meta.get("nodes") != NODES or
            meta.get("sections") != SECTIONS or meta.get("qsa") != before["qsa"] or
            meta.get("controller") != before["controller"] or
            meta.get("total_bytes") != len(raw) or meta.get("sha256") != digest(raw)):
        raise ValueError("Raw PatchV1 packet identity/digest")
    rows = meta.get("ranges", [])
    if len(rows) != len(EXPECTED_LABELS):
        raise ValueError("Raw PatchV1 range count")
    payloads = {}
    offset = 0
    for row, label, size in zip(rows, EXPECTED_LABELS, EXPECTED_SIZES):
        if (row.get("label") != label or row.get("offset") != offset or
                row.get("size") != size or not isinstance(row.get("address"), str)):
            raise ValueError(f"Raw PatchV1 range {label}")
        payloads[label] = raw[offset:offset + size]
        offset += size
    if offset != len(raw):
        raise ValueError("Raw PatchV1 packet length")
    controls = {}
    for phase in ("pre", "post"):
        qsa = payloads[f"{phase}_qsa_controls"]
        pressure = struct.unpack_from("<d", qsa, 0x18)[0]
        temperature, speed = struct.unpack_from("<2d", qsa, 0x30)
        normal = struct.unpack_from("<3d", qsa, 0x40)
        plane = struct.unpack_from("<d", qsa, 0x58)[0]
        step = struct.unpack_from("<d", payloads[f"{phase}_qsa_contact_controls"], 0x18)[0]
        if (pressure, temperature, speed) != (AXES["GaugePressure"] + 101325.0,
                                               AXES["CarcassTemperature"], 0.0):
            raise ValueError("Raw PatchV1 operating point")
        if not all(math.isfinite(x) for x in (*normal, plane, step)) or step <= 0.0:
            raise ValueError("Raw PatchV1 contact controls")
        samples = payloads[f"{phase}_record_samples"]
        if not all(math.isfinite(x) for x in struct.unpack("<" + "d" * (SAMPLE_BYTES // 8),
                                                           samples)):
            raise ValueError("Raw PatchV1 nonfinite sample")
        controls[phase] = {"normal": normal, "plane_height_m": plane,
                           "deflection_step_m": step,
                           "sample_sha256": digest(samples)}
    if payloads["post_record_header"][0x80] != 1:
        raise ValueError("Raw PatchV1 record incomplete")
    if controls["pre"]["plane_height_m"] != controls["post"]["plane_height_m"]:
        raise ValueError("Raw PatchV1 plane changed during solve")
    return {"test_id": test_id, "case_index": 0, "controls": controls,
            "raw_sha256": digest(raw), "outer_sections": 13,
            "sample_count": NODES * 13,
            "limitation": "Prepared and pre-normalization native states; nonlinear solver is observed, not independently computed."}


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
        raise ValueError("Require virgin scheduler")
    source = Path(before["source"])
    if digest(source.read_bytes()) != EXE_SHA:
        raise ValueError("Analyzed ModMode executable changed")
    template = Path(__file__).with_suffix(".js").read_text(encoding="utf-8")
    if template.count("const cfg=CONFIG") != 1:
        raise ValueError("Raw PatchV1 hook template changed")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES,
           "sections": SECTIONS,
           "axes": [AXES["GaugePressure"], AXES["CarcassTemperature"],
                    AXES["RotationSquared"]], "compact_hex": compact.hex()}
    script = template.replace("const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    request = {"pid": pid, "script": script, "out": str(out.resolve()),
               "qsa": before["qsa"], "controller": before["controller"],
               "timeout": timeout}
    bridge = Path(__file__).with_name("capture_rf2_sport_patch_raw_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps(request), text=True, check=True)
    observations = []
    for test in range(5, 15):
        meta = json.loads((out / f"test-{test}-ranges.json").read_text(encoding="utf-8"))
        observations.append(decode_test(meta, (out / f"test-{test}.bin").read_bytes(),
                                        before, test))
    if digest(source.read_bytes()) != EXE_SHA or digest(tgm.read_bytes()) != PROBE_SHA:
        raise ValueError("Source/TGM changed during raw PatchV1 capture")
    save_json(out / "observation.json", {"tests": observations})
    save_json(out / "manifest.json", {"source_sha256": EXE_SHA,
              "tgm_sha256": PROBE_SHA, "script_sha256": digest(script.encode()),
              "compact_lookup_sha256": digest(compact),
              "tests": [{"id": row["test_id"], "sha256": row["raw_sha256"]}
                        for row in observations]})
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
