"""Opt-in bounded native ModMode CRT sine/cosine output sweep.

The target functions receive only finite nonnegative double values below 2*pi.
No live process is attached when this module is imported or tested.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import struct
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from capture_rf2_qsa_snapshot import capture
from capture_rf2_fy_force_stages import SOURCE_SHA, TGM_SHA, digest, save_json
from tyres.reconstruction.qsa_native_crt_trig import sin_cos


ANALYSIS_PE_SHA = "f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa"
FUNCTIONS = {"sin": 0x55EED0, "cos": 0x55E720}
PROLOGUE = "4881ecf8000000660f57d2f20f11"
MAX_ANGLES = 1024


def bits(value: float) -> str:
    return struct.pack("<d", value).hex()


def value(hex_bytes: str) -> float:
    if not isinstance(hex_bytes, str) or len(hex_bytes) != 16:
        raise ValueError("Expected one binary64 as eight little-endian bytes")
    return struct.unpack("<d", bytes.fromhex(hex_bytes))[0]


def test_angles() -> list[str]:
    """Deterministic QSA angles, branch neighbors and held-out random inputs."""
    values = [i * math.tau / 210 for i in range(210)]
    for edge in (math.pi / 4, math.pi / 2, math.pi, 3 * math.pi / 2):
        values.extend((math.nextafter(edge, 0.0), edge,
                       math.nextafter(edge, math.inf)))
    values.extend((0.0, 2.0 ** -27, 2.0 ** -13, math.nextafter(math.tau, 0.0)))
    rng = random.Random(20261130)
    values.extend(rng.random() * math.tau for _ in range(512))
    unique = list(dict.fromkeys(bits(x) for x in values))
    if not 0 < len(unique) <= MAX_ANGLES:
        raise ValueError("Angle count outside bound")
    return unique


def validate(results: dict, before: dict, inputs: list[str]) -> dict:
    if results.get("kind") != "crt_trig_sweep" or results.get("qsa") != before["qsa"]:
        raise ValueError("Native sweep identity")
    pairs = results.get("pairs")
    if not isinstance(pairs, list) or len(pairs) != len(inputs):
        raise ValueError("Native sweep count")
    mismatches = []
    for i, (row, input_hex) in enumerate(zip(pairs, inputs)):
        if not isinstance(row, dict) or row.get("input_le64") != input_hex:
            raise ValueError("Native sweep input order")
        native_sine, native_cosine = value(row.get("sin_le64")), value(row.get("cos_le64"))
        angle = value(input_hex)
        if not (0 <= angle < math.tau and math.isfinite(native_sine) and
                math.isfinite(native_cosine) and abs(native_sine) <= 1.0 and
                abs(native_cosine) <= 1.0):
            raise ValueError("Native sweep value outside finite-angle domain")
        predicted = sin_cos(angle)
        for kind, observed, expected in (("sin", native_sine, predicted[0]),
                                         ("cos", native_cosine, predicted[1])):
            if bits(observed) != bits(expected):
                mismatches.append({"ordinal": i, "angle_le64": input_hex,
                                   "function": kind, "native_le64": bits(observed),
                                   "reconstructed_le64": bits(expected),
                                   "native": observed, "reconstructed": expected})
    return {"angles": len(inputs), "components": len(inputs) * 2,
            "exact_binary64": len(inputs) * 2 - len(mismatches),
            "mismatches": mismatches}


def run(pid: int, tgm: Path, out: Path, *, timeout: int = 120) -> Path:
    if out.exists() or not 1 <= timeout <= 600 or digest(tgm.read_bytes()) != TGM_SHA:
        raise ValueError("Fresh output, exact R1 TGM and bounded timeout required")
    before = capture(pid, tgm)
    source = Path(before["source"])
    if (digest(source.read_bytes()) != SOURCE_SHA or before["source_sha256"] != SOURCE_SHA or
            (before["nodes"], before["layers"], before["sections"]) != (69, 2, 210) or
            any(before["ui_flags"].values())):
        raise ValueError("ModMode source/profile/idle identity changed")
    inputs = test_angles()
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"],
           "prologue": PROLOGUE, "functions": FUNCTIONS, "angles": inputs,
           "max_angles": MAX_ANGLES}
    script = Path(__file__).with_suffix(".js").read_text(encoding="utf-8").replace(
        "const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    out.mkdir(parents=True)
    save_json(out / "before.json", before)
    bridge = Path(__file__).with_name("capture_rf2_crt_trig_sweep_bridge.mjs")
    subprocess.run(["node", str(bridge)], input=json.dumps({
        "pid": pid, "script": script, "out": str(out.resolve()), "qsa": before["qsa"],
        "angles": len(inputs), "timeout": timeout}), text=True, check=True)
    raw = (out / "results.json").read_bytes()
    report = validate(json.loads(raw), before, inputs)
    if digest(source.read_bytes()) != SOURCE_SHA or digest(tgm.read_bytes()) != TGM_SHA:
        raise ValueError("Source/TGM changed during sweep")
    save_json(out / "comparison.json", report)
    save_json(out / "manifest.json", {"source_sha256": SOURCE_SHA,
              "tgm_sha256": TGM_SHA, "analysis_pe_sha256": ANALYSIS_PE_SHA,
              "script_sha256": hashlib.sha256(script.encode()).hexdigest(),
              "results_sha256": hashlib.sha256(raw).hexdigest(),
              "angle_count": len(inputs), "exact_binary64": report["exact_binary64"],
              "limitations": ["NativeFunction calls run on a Frida thread inside ModMode",
                              "Only finite [0, 2*pi) input angles", "No full tyre model validation"]})
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    print(run(args.pid, args.tgm, args.out, timeout=args.timeout))
