"""Validate PatchV1 setup from a retained solved native structural grid.

The structural record is a native oracle from a separate matched run. The
interpolation, section projection, extrema and ten test heights are ours.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_qsa_matrix import digest  # noqa: E402
from capture_rf2_sport_patch_raw import decode_test, NODES, SECTIONS  # noqa: E402
from compare_sport_patch_raw_to_processed import _spans, _samples  # noqa: E402
from tyres.reconstruction.qsa_patch_structural_grid import prepare_patch_from_grid  # noqa: E402

MATRIX = ROOT / "tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130"
RAW = ROOT / "tyres/output/reconstruction/sport225-patch-raw-20261130-18132"


def replay(matrix_dir: Path = MATRIX, raw_dir: Path = RAW) -> dict:
    matrix_manifest = json.loads((matrix_dir / "manifest.json").read_text())
    raw_manifest = json.loads((raw_dir / "manifest.json").read_text())
    if any(matrix_manifest[k] != raw_manifest[k] for k in
           ("source_sha256", "tgm_sha256", "compact_lookup_sha256")):
        raise ValueError("Structural grid and contact capture identities differ")
    matrix_meta = json.loads((matrix_dir / "matrix-ranges.json").read_text())
    matrix_bytes = (matrix_dir / "matrix.bin").read_bytes()
    if digest(matrix_bytes) != matrix_manifest["observation"]["raw_sha256"]:
        raise ValueError("Structural matrix packet digest changed")
    record = struct.unpack("<220d", _spans(matrix_meta, matrix_bytes)["lookup_record"])
    prepared = prepare_patch_from_grid(
        (record,), axis_counts=(1, 1, 1), nodes=NODES, case=0,
        sections=SECTIONS, normal=(0.0, 1.0, 0.0))
    before = json.loads((raw_dir / "before.json").read_text())
    exact = 0
    maximum = 0.0
    heights_exact = 0
    for offset, test_id in enumerate(range(5, 15)):
        meta = json.loads((raw_dir / f"test-{test_id}-ranges.json").read_text())
        packet = (raw_dir / f"test-{test_id}.bin").read_bytes()
        observed = decode_test(meta, packet, before, test_id)
        if raw_manifest["tests"][offset] != {
                "id": test_id, "sha256": observed["raw_sha256"]}:
            raise ValueError("Contact packet digest changed")
        actual = _samples(_spans(meta, packet)["pre_record_samples"])
        height = observed["controls"]["post"]["plane_height_m"]
        heights_exact += struct.pack("<d", height) == struct.pack(
            "<d", prepared["plane_heights_m"][offset])
        if observed["controls"]["post"]["deflection_step_m"] != prepared[
                "nominal_deflection_step_m"]:
            raise ValueError("Nominal deflection spacing differs")
        for node in range(NODES):
            for circ in range(13):
                predicted = prepared["prepared_penetrations_m"][offset][node][circ]
                native = actual[node][circ][0]
                exact += struct.pack("<d", predicted) == struct.pack("<d", native)
                maximum = max(maximum, abs(predicted - native))
    return {"input_provenance": "native solved one-point structural LookupV2 record; independent matched native contact run",
            "matrix_manifest_sha256": digest((matrix_dir / "manifest.json").read_bytes()),
            "raw_manifest_sha256": digest((raw_dir / "manifest.json").read_bytes()),
            "identity": {k: matrix_manifest[k] for k in
                         ("source_sha256", "tgm_sha256", "compact_lookup_sha256")},
            "plane_heights_bitwise_equal": heights_exact,
            "plane_heights_total": 10,
            "nominal_deflection_step_bitwise_equal": True,
            "prepared_penetrations_bitwise_equal": exact,
            "prepared_penetrations_total": 10 * NODES * 13,
            "prepared_penetrations_max_abs_error_m": maximum,
            "structural_grid_source_generated": False,
            "contact_tests_source_generated": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, default=MATRIX)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    report = replay(args.matrix, args.raw)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key: report[key] for key in (
        "plane_heights_bitwise_equal", "prepared_penetrations_bitwise_equal",
        "prepared_penetrations_total", "prepared_penetrations_max_abs_error_m")}, indent=2))


if __name__ == "__main__":
    main()
