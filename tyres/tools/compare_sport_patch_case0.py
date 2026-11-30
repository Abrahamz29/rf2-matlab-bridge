"""Compare one captured Sport225 PatchV1 working D vector with source replay."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from capture_rf2_sport_patch_case0 import NODES, decode_packet
from capture_rf2_qsa_matrix import save_json
from tyres.reconstruction.qsa_patch_d import patch_d_case


def compare(meta: dict, raw: bytes, before: dict) -> dict:
    observation = decode_packet(meta, raw, before)
    spans = {row["label"]: raw[row["offset"]:row["offset"] + row["size"]]
             for row in meta["ranges"]}
    tests = []
    for test in range(10):
        values = struct.unpack("<" + "d" * (NODES * 13 * 4),
                               spans[f"record_samples_{test}"])
        tests.append([[(values[(node * 13 + circ) * 4],
                        values[(node * 13 + circ) * 4 + 3])
                       for circ in range(13)] for node in range(NODES)])
    materials = [[tests[test][node] for test in range(10)]
                 for node in range(NODES)]
    expected = patch_d_case(materials, observation["deflection_step_m"])
    native = struct.unpack("<" + "f" * len(expected), spans["patch_d"])
    exact = sum(struct.pack("<f", a) == struct.pack("<f", b)
                for a, b in zip(expected, native))
    max_error = max(abs(a - b) for a, b in zip(expected, native))
    return {"raw_sha256": observation["raw_sha256"],
            "d_sha256": observation["d_sha256"],
            "compared_float32": len(expected), "exact_float32": exact,
            "max_absolute_error": max_error,
            "limitation": "Source replay of observed processed contact records for one completed case; no contact-test generation or physical force validation."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a fresh output path")
    meta = json.loads((args.capture / "patch-ranges.json").read_text(encoding="utf-8"))
    before = json.loads((args.capture / "before.json").read_text(encoding="utf-8"))
    report = compare(meta, (args.capture / "patch.bin").read_bytes(), before)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    save_json(args.out, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
