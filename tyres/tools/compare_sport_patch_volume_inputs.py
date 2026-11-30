"""Compare native Sport225 Patch case-0 load/volume pairs across two runs.

The cubic is reconstructed from observed test headers. This does not compare
against a native emitted PatchR coefficient block or solve the contact tests.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from capture_rf2_qsa_matrix import digest, save_json
from capture_rf2_sport_patch_raw import decode_test
from capture_rf2_sport_patch_case0 import decode_packet
from tyres.reconstruction.qsa_volume import fit_patch_volume


def _span(meta: dict, raw: bytes, label: str) -> bytes:
    row = next((r for r in meta["ranges"] if r["label"] == label), None)
    if row is None:
        raise ValueError(f"Missing {label}")
    return raw[row["offset"]:row["offset"] + row["size"]]


def compare(raw_dir: Path, processed_dir: Path) -> dict:
    raw_manifest = json.loads((raw_dir / "manifest.json").read_text(encoding="utf-8"))
    processed_manifest = json.loads((processed_dir / "manifest.json").read_text(encoding="utf-8"))
    for key in ("source_sha256", "tgm_sha256", "compact_lookup_sha256"):
        if raw_manifest[key] != processed_manifest[key]:
            raise ValueError(f"Cross-run {key} differs")
    before = json.loads((raw_dir / "before.json").read_text(encoding="utf-8"))
    processed_before = json.loads((processed_dir / "before.json").read_text(encoding="utf-8"))
    if tuple(row["outer"] for row in before["profile"]) != tuple(
        row["outer"] for row in processed_before["profile"]
    ):
        raise ValueError("Cross-run initial profile differs")
    processed_meta = json.loads((processed_dir / "patch-ranges.json").read_text(encoding="utf-8"))
    processed_bytes = (processed_dir / "patch.bin").read_bytes()
    processed_observation = decode_packet(processed_meta, processed_bytes, processed_before)
    if processed_manifest["observation"]["raw_sha256"] != digest(processed_bytes):
        raise ValueError("Processed manifest packet digest differs")
    raw_pairs = []
    processed_pairs = []
    rows = []
    for offset, test_id in enumerate(range(5, 15)):
        meta = json.loads((raw_dir / f"test-{test_id}-ranges.json").read_text(encoding="utf-8"))
        raw = (raw_dir / f"test-{test_id}.bin").read_bytes()
        observation = decode_test(meta, raw, before, test_id)
        if raw_manifest["tests"][offset] != {"id": test_id, "sha256": observation["raw_sha256"]}:
            raise ValueError("Raw manifest packet digest differs")
        raw_header = _span(meta, raw, "post_record_header")
        processed_header = _span(processed_meta, processed_bytes, f"record_header_{offset}")
        raw_words = raw_header[0x88:0x98]
        processed_words = processed_header[0x88:0x98]
        raw_pair = struct.unpack("<2d", raw_words)
        processed_pair = struct.unpack("<2d", processed_words)
        raw_pairs.append(raw_pair)
        processed_pairs.append(processed_pair)
        rows.append({"test_id": test_id, "raw": raw_pair,
                     "processed": processed_pair, "bitwise_equal": raw_words == processed_words})
    raw_fit = fit_patch_volume(raw_pairs)
    processed_fit = fit_patch_volume(processed_pairs)
    if not all(row["bitwise_equal"] for row in rows):
        raise ValueError("Cross-run volume inputs differ")
    return {"source_sha256": raw_manifest["source_sha256"],
            "tgm_sha256": raw_manifest["tgm_sha256"],
            "raw_manifest_sha256": digest((raw_dir / "manifest.json").read_bytes()),
            "processed_manifest_sha256": digest((processed_dir / "manifest.json").read_bytes()),
            "processed_test_id": processed_observation["test_id"],
            "pairs": rows, "exact_pair_words": 20,
            "selected_test_ids": [5 + i for i in raw_fit["sample_indices"]],
            "cubic_status": raw_fit["solve"].status,
            "cubic_coefficients": raw_fit["patch_r10_13"],
            "cross_run_fit_bitwise_equal": all(
                struct.pack("<d", a) == struct.pack("<d", b)
                for a, b in zip(raw_fit["patch_r10_13"], processed_fit["patch_r10_13"])),
            "limitation": "Native test inputs agree across separate runs; native final PatchR coefficients were not captured."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_dir", type=Path)
    parser.add_argument("processed_dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = compare(args.raw_dir, args.processed_dir)
    if args.out is not None:
        save_json(args.out, result)
    print(f"{result['exact_pair_words']}/20 native load/volume words equal; "
          f"cubic status {result['cubic_status']}")


if __name__ == "__main__":
    main()
