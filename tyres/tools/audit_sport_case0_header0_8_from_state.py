"""Audit Sport225 LookupV2 baseline scalar serialization from native solved nodes.

This tests observer arithmetic only. It does not independently solve Case 0.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_combined_firststeps import decode_early
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA
from tyres.reconstruction.qsa_air_volume import air_volume
from tyres.reconstruction.qsa_observers import ring_center, ring_inertia, total_inertia
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.tgm_input import load_tgm


CAPTURE = ROOT / "tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568"
TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"
STATE_COUNT = 49 * 2 * 122


def audit(capture: Path = CAPTURE, tgm: Path = TGM) -> dict:
    before = json.loads((capture / "before.json").read_bytes())
    manifest = json.loads((capture / "manifest.json").read_bytes())
    meta = json.loads((capture / "early-0-ranges.json").read_bytes())
    raw = (capture / "early-0.bin").read_bytes()
    observed = decode_early(meta, raw, before, 0)
    model = load_tgm(tgm).require_valid()
    if (model.sha256 != PROBE_SHA or before["tgm_sha256"] != PROBE_SHA or
            before["source_sha256"] != EXE_SHA or
            manifest["early_sha256"]["0"] != observed["packet_sha256"] or
            observed["step"] != 19999 or not observed["outer_profile_matches_idle"]):
        raise ValueError("Sport225 native/TGM baseline identity")
    state_range = next(r for r in meta["ranges"] if r["label"] == "states")
    qsa_range = next(r for r in meta["ranges"] if r["label"] == "qsa_matrix_header")
    states = raw[state_range["offset"]:state_range["offset"] + state_range["size"]]
    qsa = raw[qsa_range["offset"]:qsa_range["offset"] + qsa_range["size"]]
    if len(states) != STATE_COUNT * 0xb0 or len(qsa) != 0x3d8:
        raise ValueError("Complete native state/header required")
    positions = tuple(struct.unpack_from("<3d", states, i * 0xb0 + 0x30)
                      for i in range(STATE_COUNT))
    masses = tuple(struct.unpack_from("<d", states, i * 0xb0 + 0x48)[0]
                   for i in range(STATE_COUNT))
    factors = tuple(_field(node, "RingAndRim")[0] for node in model.nodes)
    inner_x = tuple(row["inner"][0] for row in before["profile"])
    inertia = total_inertia(positions, masses)
    ring = ring_center(positions, masses, factors,
                       section_count=122, layer_count=2)
    ring_i = ring_inertia(positions, masses, factors,
                          section_count=122, layer_count=2)
    volume = air_volume(positions, inner_x, section_count=122,
                        layer_count=2, rim_volume=struct.unpack_from("<d", qsa, 0x120)[0],
                        axisymmetric=True).volume
    calculated = (*inertia, ring.center[0], None, *ring_i, volume)
    stored = tuple(observed["baseline_header0_8"])
    indices = (0, 1, 2, 3, 5, 6, 7, 8)
    exact = {str(i): struct.pack("<d", calculated[i]) == struct.pack("<d", stored[i])
             for i in indices}
    first = next(({"field": i, "calculated": calculated[i], "stored": stored[i],
                   "abs_error": abs(calculated[i] - stored[i])}
                  for i in indices if not exact[str(i)]), None)
    return {"capture_manifest_sha256": hashlib.sha256((capture / "manifest.json").read_bytes()).hexdigest(),
            "native_packet_sha256": observed["packet_sha256"],
            "source_tgm_sha256": model.sha256, "native_state_count": STATE_COUNT,
            "calculated": calculated, "stored": stored, "per_field_exact": exact,
            "exact_words": sum(exact.values()), "total_words": len(indices),
            "first_mismatch": first,
            "scope": "Native solved Case-0 node state -> baseline header 0..3,5..8; header4/rotation separately audited; no independent QSA solve"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, default=CAPTURE)
    parser.add_argument("--tgm", type=Path, default=TGM)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = audit(args.capture, args.tgm)
    if args.out is not None:
        if args.out.exists():
            parser.error("Fresh output path required")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("exact_words", "total_words", "first_mismatch")}))


if __name__ == "__main__":
    main()
