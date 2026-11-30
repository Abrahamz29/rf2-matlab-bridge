"""Audit ten Sport225 raw PatchV1 tests against completed case-0 records.

The two captures come from separate fresh native runs with the same source
TGM and executable. This comparator checks raw sample production and replays
the source-derived area, reverse-test fallback and cross-profile fill.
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
from capture_rf2_sport_patch_case0 import decode_packet
from capture_rf2_sport_patch_raw import NODES, SECTIONS, decode_test
from tyres.reconstruction.qsa_patch_cross_fill import fill_patch_contact_records
from tyres.reconstruction.qsa_patch_test_area import (
    patch_node_load_density_with_fallback, patch_profile_area,
)


def _spans(meta: dict, raw: bytes) -> dict[str, bytes]:
    return {row["label"]: raw[row["offset"]:row["offset"] + row["size"]]
            for row in meta["ranges"]}


def _samples(raw: bytes) -> tuple[tuple[tuple[float, ...], ...], ...]:
    values = tuple(struct.iter_unpack("<4d", raw))
    if len(values) != NODES * 13:
        raise ValueError("Expected 49 by 13 raw samples")
    return tuple(tuple(values[node * 13:(node + 1) * 13])
                 for node in range(NODES))


def _bitwise_stats(a, b) -> dict:
    pairs = tuple(zip(a, b))
    if len(a) != len(b):
        raise ValueError("Compared vector lengths differ")
    mismatches = [(i, x, y) for i, (x, y) in enumerate(pairs)
                  if struct.pack("<d", x) != struct.pack("<d", y)]
    return {"exact": len(pairs) - len(mismatches), "total": len(pairs),
            "max_abs": max((abs(x - y) for _, x, y in mismatches), default=0.0),
            "first_mismatch": mismatches[0] if mismatches else None}


def _flat(records, field: int):
    return tuple(records[test][node][circ][field]
                 for test in range(10) for node in range(NODES)
                 for circ in range(13))


def compare(raw_dir: Path, processed_dir: Path) -> dict:
    raw_manifest = json.loads((raw_dir / "manifest.json").read_text(encoding="utf-8"))
    processed_manifest = json.loads((processed_dir / "manifest.json").read_text(encoding="utf-8"))
    if any(raw_manifest[key] != processed_manifest[key]
           for key in ("source_sha256", "tgm_sha256", "compact_lookup_sha256")):
        raise ValueError("Raw and processed source identities differ")
    before = json.loads((raw_dir / "before.json").read_text(encoding="utf-8"))
    processed_before = json.loads((processed_dir / "before.json").read_text(encoding="utf-8"))
    if tuple(item["outer"] for item in before["profile"]) != tuple(
            item["outer"] for item in processed_before["profile"]):
        raise ValueError("Prepared profiles differ across native runs")
    raw_tests = []
    raw_record_hashes = []
    sample_projection = []
    preparation_to_solve = []
    plane_heights = []
    deflection_steps = []
    for test in range(5, 15):
        meta = json.loads((raw_dir / f"test-{test}-ranges.json").read_text(encoding="utf-8"))
        raw = (raw_dir / f"test-{test}.bin").read_bytes()
        observation = decode_test(meta, raw, before, test)
        if raw_manifest["tests"][test - 5] != {"id": test, "sha256": observation["raw_sha256"]}:
            raise ValueError("Manifest/raw-test digest differs")
        spans = _spans(meta, raw)
        raw_record_hashes.append({"test": test, "header_sha256": digest(spans["post_record_header"]),
                                  "sample_sha256": digest(spans["post_record_samples"])})
        samples = _samples(spans["post_record_samples"])
        prepared = _samples(spans["pre_record_samples"])
        raw_tests.append(samples)
        plane = observation["controls"]["post"]["plane_height_m"]
        plane_heights.append(plane)
        deflection_steps.append(observation["controls"]["post"]["deflection_step_m"])
        preparation_to_solve.append({
            "test": test,
            "fields": {str(field): _bitwise_stats(
                tuple(prepared[node][circ][field] for node in range(NODES)
                      for circ in range(13)),
                tuple(samples[node][circ][field] for node in range(NODES)
                      for circ in range(13)))
                for field in range(4)},
            "positive_raw_contact_scalars": sum(
                sample[2] > 0.0 for profile in samples for sample in profile)})
        nx, ny, nz = observation["controls"]["post"]["normal"]
        predicted_depths = []
        predicted_loads = []
        actual_depths = []
        actual_loads = []
        for profile in range(NODES):
            for circ in range(13):
                state = spans[f"post_outer_section_{circ}"]
                offset = profile * 0xb0
                x, y, z = struct.unpack_from("<3d", state, offset + 0x30)
                predicted_depths.append(plane - ((y * ny + nx * x) + z * nz))
                predicted_loads.append(struct.unpack_from("<d", state, offset + 0x90)[0])
                actual_depths.append(samples[profile][circ][1])
                actual_loads.append(samples[profile][circ][2])
        sample_projection.append({"test": test,
                                  "depth": _bitwise_stats(predicted_depths, actual_depths),
                                  "load": _bitwise_stats(predicted_loads, actual_loads)})
    processed_meta = json.loads((processed_dir / "patch-ranges.json").read_text(encoding="utf-8"))
    processed_raw = (processed_dir / "patch.bin").read_bytes()
    processed_observation = decode_packet(processed_meta, processed_raw, processed_before)
    if processed_observation["deflection_step_m"] != deflection_steps[0]:
        raise ValueError("Nominal deflection spacing differs across native runs")
    processed_spans = _spans(processed_meta, processed_raw)
    processed_tests = tuple(_samples(processed_spans[f"record_samples_{test}"])
                            for test in range(10))
    raw_tests = tuple(raw_tests)
    areas = patch_profile_area(tuple(tuple(item["outer"][:2])
                                     for item in before["profile"]), SECTIONS)
    rebuilt = [[[list(sample) for sample in profile] for profile in test]
               for test in raw_tests]
    for profile in range(NODES):
        positions = tuple(tuple(raw_tests[test][profile][circ][0] for circ in range(13))
                          for test in range(10))
        loads = tuple(tuple(raw_tests[test][profile][circ][2] for circ in range(13))
                      for test in range(10))
        densities = patch_node_load_density_with_fallback(positions, loads, areas[profile])
        for test in range(10):
            for circ in range(13):
                rebuilt[test][profile][circ][3] = densities[test][circ]
    after_fallback = tuple(tuple(tuple(tuple(sample) for sample in profile)
                                 for profile in test) for test in rebuilt)
    after_fill = fill_patch_contact_records(after_fallback)
    field_comparison = {
        str(field): {"raw_vs_processed": _bitwise_stats(_flat(raw_tests, field),
                                                        _flat(processed_tests, field)),
                     "replay_vs_processed": _bitwise_stats(_flat(after_fill, field),
                                                           _flat(processed_tests, field))}
        for field in range(4)
    }
    if len(set(deflection_steps)) != 1:
        raise ValueError("Case-0 nominal deflection spacing changed between tests")
    delta = deflection_steps[0] * 11.0 / 0.3
    z_min = plane_heights[0] - (0.5 / 9.5) * 0.4 * delta
    plane_errors = tuple(abs(height - (z_min + ((test + 0.5) / 9.5) * 0.4 * delta))
                         for test, height in enumerate(plane_heights))
    return {"identity": {"raw_manifest_sha256": digest((raw_dir / "manifest.json").read_bytes()),
                         "processed_manifest_sha256": digest((processed_dir / "manifest.json").read_bytes()),
                         "source_sha256": raw_manifest["source_sha256"],
                         "tgm_sha256": raw_manifest["tgm_sha256"]},
            "raw_test_ids": tuple(range(5, 15)),
            "raw_record_hashes": raw_record_hashes,
            "plane_sweep": {"heights_m": plane_heights,
                            "nominal_deflection_step_m": deflection_steps[0],
                            "inferred_z_min_m": z_min,
                            "inferred_z_edge_minus_min_m": delta,
                            "max_formula_error_m": max(plane_errors)},
            "preparation_to_solve": preparation_to_solve,
            "sample_from_solved_outer_state": sample_projection,
            "processed_d_sha256": processed_observation["d_sha256"],
            "field_comparison": field_comparison,
            "limitation": "Separate native runs; source-derived area/fallback/fill replay, but raw contact solver and full structural state remain native-supplied."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("processed", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    report = compare(args.raw, args.processed)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    save_json(args.out, report)
    print(json.dumps({"fields": report["field_comparison"],
                      "sample_projection": report["sample_from_solved_outer_state"]},
                     indent=2))


if __name__ == "__main__":
    main()
