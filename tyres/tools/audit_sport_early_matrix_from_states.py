"""Replay Sport225 early matrix assignments from retained native return states.

This validates the observer/reduction boundary. Native solved node states are
inputs, so this is not an independently converged structural solver.
"""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tyres.reconstruction.qsa_compliance import (
    compliance_from_tests, initial_compliance,
)
from tyres.reconstruction.qsa_observers import observe_ring
from tyres.reconstruction.qsa_native_crt_trig import sin_cos
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.capture_rf2_sport_combined_firststeps import decode_early


COUNT = 11956
STATE_SIZE = 176


def _span(meta: dict, raw: bytes, label: str) -> bytes:
    row = next(r for r in meta["ranges"] if r["label"] == label)
    return raw[row["offset"]:row["offset"] + row["size"]]


def audit(folder: Path, tgm: Path, *, trig: str = "math") -> dict:
    if trig not in ("math", "crt"):
        raise ValueError("trig must be math or crt")
    before_raw = (folder / "before.json").read_bytes()
    before = json.loads(before_raw)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    model = load_tgm(tgm).require_valid()
    if (manifest["source_sha256"] != before["source_sha256"] or
            manifest["tgm_sha256"] != model.sha256 or
            before["tgm_sha256"] != model.sha256):
        raise ValueError("Native source/TGM identity mismatch")
    observed = json.loads((folder / "observation.json").read_bytes())
    factors = tuple(_field(node, "RingAndRim")[0] for node in model.nodes)
    inner = tuple(tuple(p["inner"]) for p in before["profile"])
    outer = tuple(tuple(p["outer"][:2]) for p in before["profile"])
    rings = []
    stage_rows = []
    mass_value = None
    for case in range(3):
        meta = json.loads((folder / f"early-{case}-ranges.json").read_bytes())
        raw = (folder / f"early-{case}.bin").read_bytes()
        native = decode_early(meta, raw, before, case)
        saved = observed["early_structural"][case]
        if (manifest["early_sha256"][str(case)] != hashlib.sha256(raw).hexdigest() or
                saved["packet_sha256"] != hashlib.sha256(raw).hexdigest() or
                tuple(saved["matrix_row_major"]) != native["matrix_row_major"]):
            raise ValueError("Saved early observation mismatch")
        if mass_value is None:
            mass_value = native["total_mass_kg"]
        elif native["total_mass_kg"] != mass_value:
            raise ValueError("Structural total mass changed")
        states = _span(meta, raw, "states")
        positions = tuple(struct.unpack_from("<3d", states, i * STATE_SIZE + 0x30)
                          for i in range(COUNT))
        masses = tuple(struct.unpack_from("<d", states, i * STATE_SIZE + 0x48)[0]
                       for i in range(COUNT))
        # The patch is local to this diagnostic process and never modifies the
        # production observer. The native CRT routine is tested separately.
        sine_patch = patch.object(math, "sin", lambda angle: sin_cos(angle)[0]) if trig == "crt" else nullcontext()
        cosine_patch = patch.object(math, "cos", lambda angle: sin_cos(angle)[1]) if trig == "crt" else nullcontext()
        with sine_patch, cosine_patch:
            ring = observe_ring(positions, masses, factors, inner, outer,
                                section_count=122, layer_count=2)
        rings.append(ring)
        stage_rows.append({"case": case, "ring_center": ring.center,
                           "ring_rotation": ring.rotation})
    baseline_native = observed["early_structural"][0]["baseline_header0_8"]
    stage_rows[0]["baseline_x_exact"] = struct.pack("<d", rings[0].center[0]) == struct.pack("<d", baseline_native[3])
    stage_rows[0]["baseline_rx_exact"] = struct.pack("<d", rings[0].rotation[0]) == struct.pack("<d", baseline_native[4])
    for case in (1, 2):
        native = observed["early_structural"][case]["matrix_row_major"]
        predicted = compliance_from_tests(initial_compliance(), mass_value,
                                          rings[0], rings[1], rings[2], rings[0], rings[0],
                                          through_test=case)["matrix"]
        flat = tuple(value for row in predicted for value in row)
        comparisons = tuple(struct.pack("<d", a) == struct.pack("<d", b)
                            for a, b in zip(flat, native))
        stage_rows[case]["matrix_exact_words"] = sum(comparisons)
        stage_rows[case]["matrix_total_words"] = 36
        stage_rows[case]["first_matrix_mismatch"] = next((i for i, yes in enumerate(comparisons) if not yes), None)
        stage_rows[case]["max_matrix_abs_error"] = max(abs(a-b) for a, b in zip(flat, native))
        stage_rows[case]["matrix_source"] = flat
        stage_rows[case]["matrix_native"] = native
    return {"source_sha256": before["source_sha256"],
            "tgm_sha256": model.sha256,
            "section_trigonometry": trig,
            "native_manifest_sha256": hashlib.sha256((folder / "manifest.json").read_bytes()).hexdigest(),
            "rows": stage_rows,
            "scope": "Native solved states are inputs; observer/reduction replay only."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--trig", choices=("math", "crt"), default="math")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = audit(args.capture, args.tgm, trig=args.trig)
    if args.out:
        if args.out.exists():
            parser.error("Fresh output path required")
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"baseline_x_exact": result["rows"][0]["baseline_x_exact"],
                      "baseline_rx_exact": result["rows"][0]["baseline_rx_exact"],
                      "matrix_exact_words": [r.get("matrix_exact_words") for r in result["rows"]]}))


if __name__ == "__main__":
    main()
