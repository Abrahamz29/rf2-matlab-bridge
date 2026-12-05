"""Connect a solved source Case0 profile to the independent Patch plane setup.

Native packets are comparison targets only. Case0 source checkpoint still has
native-supplied initial controller/snapshot provenance; later cases are absent.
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
from predict_sport_case0_first4 import _settings  # noqa: E402
from sport_case0_checkpoint import load  # noqa: E402
from tyres.reconstruction.qsa_automated import prepare_structural_test  # noqa: E402
from tyres.reconstruction.qsa_lookup_profile_direction import lookup_profile_from_solved_state  # noqa: E402
from tyres.reconstruction.qsa_patch_structural_grid import prepare_patch_from_profiles  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402

SOURCE = ROOT / "tyres/output/reconstruction/sport225-case0-source-current-20261130.checkpoint"
SOURCE_REPORT = ROOT / "tyres/output/reconstruction/sport225-case0-source-current-20261130.json"
MATRIX = ROOT / "tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130"
RAW = ROOT / "tyres/output/reconstruction/sport225-patch-raw-20261130-18132"
TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"


def replay(profile_out: Path | None = None) -> dict:
    manifest_path = SOURCE / "manifest.json"
    source_manifest = json.loads(manifest_path.read_text())
    source_report = json.loads(SOURCE_REPORT.read_text())
    if (source_report["complete"] is not True or
            source_report["steps"] != 20000 or
            source_manifest["provenance"]["tgm"] != digest(TGM.read_bytes())):
        raise ValueError("Converged source Case0 identity required")
    before_path = MATRIX / "before.json"
    if digest(before_path.read_bytes()) != source_manifest["provenance"]["native_snapshot"]:
        raise ValueError("Case0 source start snapshot differs")
    before = json.loads(before_path.read_text())
    model = load_tgm(TGM).require_valid()
    settings = _settings(before, before["total_mass"], model.axes)
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    state, _, _, steps, _, _ = load(
        SOURCE, prepared.state, expected_source=source_manifest["provenance"],
        count=len(prepared.state.positions))
    if steps != 20000:
        raise ValueError("Case0 checkpoint completion step differs")
    assembly = prepared.assembly_inputs
    source_profile = lookup_profile_from_solved_state(
        state.positions, assembly["inner_geometry"], assembly["outer_geometry"],
        section_count=assembly["sections"], layer_count=assembly["layers"])
    profile_bytes = struct.pack(f"<{len(source_profile)}d", *source_profile)
    setup = prepare_patch_from_profiles(
        (source_profile,), axis_counts=(1, 1, 1), nodes=NODES,
        case=0, sections=SECTIONS, normal=(0.0, 1.0, 0.0))
    matrix_meta = json.loads((MATRIX / "matrix-ranges.json").read_text())
    matrix_values = struct.unpack(
        "<220d", _spans(matrix_meta, (MATRIX / "matrix.bin").read_bytes())["lookup_record"])
    native_profile = matrix_values[24:]
    raw_manifest = json.loads((RAW / "manifest.json").read_text())
    raw_before = json.loads((RAW / "before.json").read_text())
    height_errors = []
    prepared_errors = []
    for offset, test_id in enumerate(range(5, 15)):
        meta = json.loads((RAW / f"test-{test_id}-ranges.json").read_text())
        raw = (RAW / f"test-{test_id}.bin").read_bytes()
        observed = decode_test(meta, raw, raw_before, test_id)
        if raw_manifest["tests"][offset] != {
                "id": test_id, "sha256": observed["raw_sha256"]}:
            raise ValueError("Raw contact packet digest differs")
        expected_height = observed["controls"]["post"]["plane_height_m"]
        height_errors.append(abs(setup["plane_heights_m"][offset] - expected_height))
        samples = _samples(_spans(meta, raw)["pre_record_samples"])
        prepared_errors.extend(
            abs(setup["prepared_penetrations_m"][offset][node][circ] -
                samples[node][circ][0])
            for node in range(NODES) for circ in range(13))
    if profile_out is not None:
        if profile_out.exists():
            raise FileExistsError("Fresh source profile path required")
        profile_out.parent.mkdir(parents=True, exist_ok=True)
        profile_out.write_bytes(profile_bytes)
    return {"input_provenance": "TGM-built converged Case0 source checkpoint; native initial controller/snapshot in its history; native matrix and raw tests comparison only",
            "source_checkpoint_manifest_sha256": digest(manifest_path.read_bytes()),
            "source_profile_doubles": len(source_profile),
            "source_profile_sha256": digest(profile_bytes),
            "source_profile_path": None if profile_out is None else str(profile_out),
            "source_vs_native_profile_bitwise_equal": sum(
                struct.pack("<d", a) == struct.pack("<d", b)
                for a, b in zip(source_profile, native_profile)),
            "source_vs_native_profile_max_abs_error_m": max(
                abs(a - b) for a, b in zip(source_profile, native_profile)),
            "plane_height_max_abs_error_m": max(height_errors),
            "prepared_penetration_max_abs_error_m": max(prepared_errors),
            "prepared_penetrations_total": len(prepared_errors),
            "source_case0_structural_profile_used": True,
            "native_structural_record_used_for_setup": False,
            "contact_tests_source_generated": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--profile-out", type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = replay(args.profile_out)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({key: result[key] for key in (
        "source_vs_native_profile_bitwise_equal",
        "source_vs_native_profile_max_abs_error_m",
        "plane_height_max_abs_error_m",
        "prepared_penetration_max_abs_error_m")}, indent=2))


if __name__ == "__main__":
    main()
