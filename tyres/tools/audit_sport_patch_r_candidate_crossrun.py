"""Audit the complete Sport225 PatchR candidate across two retained native runs.

Both inputs are observed native contact-test records. The resulting 16-double
candidate is a source calculation; only its first final field was captured.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_qsa_matrix import digest
from compare_sport_patch_volume_inputs import compare as compare_volume_inputs
from audit_sport_patch_r0_existing import audit as audit_native_r0
from tyres.reconstruction.qsa_volume import patch_r_from_test_records


RAW = ROOT / "tyres/output/reconstruction/sport225-patch-raw-20261130-18132"
PROCESSED = ROOT / "tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130"
NODES = 49
STRIDE = 0x1A0
CENTER_X = 0xC0


def _spans(meta: dict, payload: bytes) -> dict[str, bytes]:
    return {row["label"]: payload[row["offset"]:row["offset"] + row["size"]]
            for row in meta["ranges"]}


def _candidate(headers: list[bytes], samples: list[bytes]) -> tuple[float, ...]:
    centers = [tuple(struct.unpack_from("<d", samples[i], node * STRIDE + CENTER_X)[0]
                     for node in range(NODES)) for i in (0, 9)]
    calculated = patch_r_from_test_records(
        struct.unpack_from("<16d", headers[0]),
        struct.unpack_from("<16d", headers[9]), centers[0], centers[1],
        [struct.unpack_from("<2d", header, 0x88) for header in headers])
    if (calculated["volume_fit"]["solve"].status != 0 or
            calculated["center_pair_indices"] != (24, 24)):
        raise ValueError("Sport225 PatchR candidate source branch")
    return calculated["patch_r16"]


def audit(raw_dir: Path = RAW, processed_dir: Path = PROCESSED) -> dict:
    # This validates every packet digest, identities, initial profile and all
    # 20 load/volume words before any wider cross-run comparison.
    base = compare_volume_inputs(raw_dir, processed_dir)
    if base["exact_pair_words"] != 20 or not base["cross_run_fit_bitwise_equal"]:
        raise ValueError("Cross-run Patch volume input identity")
    final_r0 = audit_native_r0(processed_dir)
    if not final_r0["r0_binary64_exact"]:
        raise ValueError("Retained native final R[0] mismatch")

    processed_meta = json.loads((processed_dir / "patch-ranges.json").read_bytes())
    processed_payload = (processed_dir / "patch.bin").read_bytes()
    processed = _spans(processed_meta, processed_payload)
    raw_headers, raw_samples = [], []
    processed_headers, processed_samples = [], []
    exact_header_words = 0
    center_words = 0
    selected_center_words = 0
    for offset, test_id in enumerate(range(5, 15)):
        meta = json.loads((raw_dir / f"test-{test_id}-ranges.json").read_bytes())
        payload = (raw_dir / f"test-{test_id}.bin").read_bytes()
        spans = _spans(meta, payload)
        raw_header = spans["post_record_header"]
        processed_header = processed[f"record_header_{offset}"]
        raw_headers.append(raw_header)
        processed_headers.append(processed_header)
        raw_samples.append(spans["post_record_samples"])
        processed_samples.append(processed[f"record_samples_{offset}"])
        exact_header_words += sum(
            raw_header[i:i + 8] == processed_header[i:i + 8]
            for i in range(0, 16 * 8, 8))
        if offset in (0, 9):
            for node in range(NODES):
                begin = node * STRIDE + CENTER_X
                center_words += (raw_samples[-1][begin:begin + 8] ==
                                 processed_samples[-1][begin:begin + 8])
            begin = 24 * STRIDE + CENTER_X
            selected_center_words += 2 * (raw_samples[-1][begin:begin + 8] ==
                                          processed_samples[-1][begin:begin + 8])

    raw_r = _candidate(raw_headers, raw_samples)
    processed_r = _candidate(processed_headers, processed_samples)
    exact_candidate_words = sum(
        struct.pack("<d", a) == struct.pack("<d", b)
        for a, b in zip(raw_r, processed_r))
    if (exact_header_words, selected_center_words, exact_candidate_words) != (160, 4, 16):
        raise ValueError("Cross-run PatchR candidate inputs/result differ")
    if struct.pack("<d", raw_r[0]) != struct.pack("<d", final_r0["native_r0"]):
        raise ValueError("Cross-run candidate R[0] differs from retained native final")
    return {
        "source_executable_sha256": base["source_sha256"],
        "source_tgm_sha256": base["tgm_sha256"],
        "raw_manifest_sha256": base["raw_manifest_sha256"],
        "processed_manifest_sha256": base["processed_manifest_sha256"],
        "raw_packet_sha256": [digest((raw_dir / f"test-{i}.bin").read_bytes())
                              for i in range(5, 15)],
        "processed_packet_sha256": digest(processed_payload),
        "first16_header_words_exact": exact_header_words,
        "first16_header_words_total": 160,
        "center_words_exact": center_words,
        "center_words_total": 98,
        "selected_center_words_exact": selected_center_words,
        "selected_center_words_total": 4,
        "candidate_r16_crossrun_exact": exact_candidate_words,
        "candidate_r16_total": 16,
        "candidate_r16": raw_r,
        "native_final_r0_exact": True,
        "native_final_r0": final_r0["native_r0"],
        "observed_final_r_fields": 1,
        "scope": "Native test-input repeatability and source candidate R[0..15] across two runs; only native final R[0] observed, no independent contact solve",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--processed", type=Path, default=PROCESSED)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = audit(args.raw, args.processed)
    if args.out is not None:
        if args.out.exists():
            parser.error("Fresh report path required")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                            encoding="utf-8")
    print(json.dumps({key: result[key] for key in
                      ("first16_header_words_exact", "center_words_exact",
                       "candidate_r16_crossrun_exact", "native_final_r0_exact")},
                     indent=2))


if __name__ == "__main__":
    main()
