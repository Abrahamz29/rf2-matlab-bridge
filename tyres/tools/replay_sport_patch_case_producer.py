"""Replay the unified PatchR/D producer from retained native solved states.

This is a formula oracle, not a source-only contact solve: prepared coordinates,
ten converged outer states, contact loads and test summaries are native inputs.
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
from capture_rf2_sport_patch_raw import NODES, SECTIONS, decode_test  # noqa: E402
from capture_rf2_sport_patch_case0 import decode_packet  # noqa: E402
from compare_sport_patch_raw_to_processed import _spans  # noqa: E402
from tyres.reconstruction.qsa_patch_case_producer import (  # noqa: E402
    SolvedPatchTest, produce_patch_case,
)
from tyres.reconstruction.qsa_patch_plane_prepare import prepare_plane_sweep  # noqa: E402

RAW = ROOT / "tyres/output/reconstruction/sport225-patch-raw-20261130-18132"
PROCESSED = ROOT / "tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130"


def _samples(raw: bytes):
    values = tuple(struct.iter_unpack("<4d", raw))
    if len(values) != NODES * 13:
        raise ValueError("Expected 49 by 13 sample records")
    return tuple(tuple(values[n * 13:(n + 1) * 13]) for n in range(NODES))


def replay(raw_dir: Path = RAW, processed_dir: Path = PROCESSED) -> dict:
    raw_dir, processed_dir = Path(raw_dir), Path(processed_dir)
    raw_manifest = json.loads((raw_dir / "manifest.json").read_text())
    processed_manifest = json.loads((processed_dir / "manifest.json").read_text())
    if any(raw_manifest[k] != processed_manifest[k]
           for k in ("source_sha256", "tgm_sha256", "compact_lookup_sha256")):
        raise ValueError("Native raw/processed identity mismatch")
    before = json.loads((raw_dir / "before.json").read_text())
    processed_before = json.loads((processed_dir / "before.json").read_text())
    profile = tuple(tuple(item["outer"][:2]) for item in before["profile"])
    if tuple(item["outer"] for item in before["profile"]) != tuple(
            item["outer"] for item in processed_before["profile"]):
        raise ValueError("Native prepared profile differs across runs")
    tests = []
    raw_field_matches = [0, 0, 0]
    first_step = None
    native_prepared = []
    native_heights = []
    for offset, test_id in enumerate(range(5, 15)):
        meta = json.loads((raw_dir / f"test-{test_id}-ranges.json").read_text())
        raw = (raw_dir / f"test-{test_id}.bin").read_bytes()
        observed = decode_test(meta, raw, before, test_id)
        if raw_manifest["tests"][offset] != {
                "id": test_id, "sha256": observed["raw_sha256"]}:
            raise ValueError("Raw test manifest packet hash")
        spans = _spans(meta, raw)
        pre = _samples(spans["pre_record_samples"])
        post = _samples(spans["post_record_samples"])
        coordinate = tuple(tuple(pre[n][c][0] for c in range(13))
                           for n in range(NODES))
        positions = []
        contact_loads = []
        for n in range(NODES):
            positions.append(tuple(struct.unpack_from(
                "<3d", spans[f"post_outer_section_{c}"], n * 0xb0 + 0x30)
                for c in range(13)))
            contact_loads.append(tuple(struct.unpack_from(
                "<d", spans[f"post_outer_section_{c}"], n * 0xb0 + 0x90)[0]
                for c in range(13)))
        control = observed["controls"]["post"]
        native_prepared.append(tuple(tuple(pre[n][c][0] for c in range(13))
                                     for n in range(NODES)))
        native_heights.append(control["plane_height_m"])
        step = control["deflection_step_m"]
        if first_step is None:
            first_step = step
        elif step != first_step:
            raise ValueError("Native nominal deflection spacing changed")
        header = spans["post_record_header"]
        tests.append(SolvedPatchTest(
            prepared_coordinate=coordinate,
            solved_positions=tuple(positions),
            contact_loads=tuple(contact_loads),
            plane_height=control["plane_height_m"],
            plane_normal=tuple(control["normal"]),
            header_first16=struct.unpack_from("<16d", header),
            load_volume=struct.unpack_from("<2d", header, 0x88),
            completed=True))
        # The producer's raw projection is checked after all ten records
        # are assembled, so the exact same formula is used downstream.

    result = produce_patch_case(tests, profile, sections=SECTIONS,
                                deflection_step=first_step)
    # Invert the first native prepared penetration only to isolate the
    # plane-sweep formula. This is a native structural-projection oracle.
    projection = tuple(tuple(native_heights[0] - value for value in row)
                       for row in native_prepared[0])
    sweep = prepare_plane_sweep(projection)
    plane_max_error = max(abs(a - b) for a, b in
                          zip(sweep["plane_heights_m"], native_heights))
    prepared_max_error = max(
        abs(sweep["prepared_penetrations_m"][t][n][c] -
            native_prepared[t][n][c])
        for t in range(10) for n in range(NODES) for c in range(13))
    for test_id in range(5, 15):
        meta = json.loads((raw_dir / f"test-{test_id}-ranges.json").read_text())
        raw = (raw_dir / f"test-{test_id}.bin").read_bytes()
        native = _samples(_spans(meta, raw)["post_record_samples"])
        produced = result["raw_records"][test_id - 5]
        for n in range(NODES):
            for c in range(13):
                for field in range(3):
                    raw_field_matches[field] += (struct.pack("<d", produced[n][c][field]) ==
                                                 struct.pack("<d", native[n][c][field]))
    processed_meta = json.loads((processed_dir / "patch-ranges.json").read_text())
    processed_raw = (processed_dir / "patch.bin").read_bytes()
    processed_observed = decode_packet(processed_meta, processed_raw, processed_before)
    if processed_observed["deflection_step_m"] != first_step:
        raise ValueError("Native raw/processed deflection spacing differs")
    spans = _spans(processed_meta, processed_raw)
    native_processed = tuple(_samples(spans[f"record_samples_{i}"])
                             for i in range(10))
    exact_processed = sum(
        struct.pack("<d", result["processed_records"][t][n][c][f]) ==
        struct.pack("<d", native_processed[t][n][c][f])
        for t in range(10) for n in range(NODES) for c in range(13)
        for f in range(4))
    native_d = spans["patch_d"]
    produced_d = struct.pack(f"<{len(result['patch_d13_f32'])}f",
                             *result["patch_d13_f32"])
    native_r0 = struct.unpack_from("<d", spans["qsa_contact_controls"], 0x20)[0]
    return {"input_provenance": "native solved states and prepared coordinates from ten raw packets; separate native processed packet",
            "raw_manifest_sha256": digest((raw_dir / "manifest.json").read_bytes()),
            "processed_manifest_sha256": digest((processed_dir / "manifest.json").read_bytes()),
            "source_executable_sha256": raw_manifest["source_sha256"],
            "source_tgm_sha256": raw_manifest["tgm_sha256"],
            "plane_sweep_projection_provenance": "inverted first native prepared penetration packet",
            "plane_height_max_abs_error_m": plane_max_error,
            "prepared_penetration_max_abs_error_m": prepared_max_error,
            "nominal_deflection_step_abs_error_m": abs(
                sweep["nominal_deflection_step_m"] - first_step),
            "raw_sample_fields_0_2_exact": raw_field_matches,
            "raw_sample_fields_0_2_total_each": 10 * NODES * 13,
            "processed_record_doubles_exact": exact_processed,
            "processed_record_doubles_total": 10 * NODES * 13 * 4,
            "produced_d_sha256": digest(produced_d),
            "native_d_sha256": processed_observed["d_sha256"],
            "d_bitwise_equal": produced_d == native_d,
            "produced_r16": result["patch_r16"],
            "native_final_r0": native_r0,
            "r0_bitwise_equal": struct.pack("<d", result["patch_r16"][0]) ==
                                struct.pack("<d", native_r0),
            "r_fields_native_observed": 1,
            "source_only_contact_tests": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW)
    parser.add_argument("--processed", type=Path, default=PROCESSED)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = replay(args.raw, args.processed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({k: result[k] for k in
                      ("raw_sample_fields_0_2_exact",
                       "plane_height_max_abs_error_m",
                       "prepared_penetration_max_abs_error_m",
                       "processed_record_doubles_exact", "d_bitwise_equal",
                       "r0_bitwise_equal", "r_fields_native_observed")}, indent=2))


if __name__ == "__main__":
    main()
