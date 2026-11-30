"""Build an R1 one-point QSA load candidate with a matching LookupV2 record.

The lookup record is copied from the verified source, not computed. PatchV1
is retained byte-for-byte. This is a native load diagnostic, not a solver result.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from tgm_container_schema import checksum, native_bytes, inspect
from tgm_container_writer import lookup_section
from tgm_lookup_extract import decode_lookup_v2, parse_sections, parse_qsa_axes


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm"
PREFIX = ROOT / "tyres/scenarios/qsa_matrix_validation/r1_210k_348k_0omega.tgm"
OUTPUT = ROOT / "tyres/scenarios/qsa_matrix_validation/r1_onepoint_matching_lookup.tgm"
SOURCE_SHA = "df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1"
PREFIX_SHA = "8b642f6b8db4c43ab1095771b571314d1a0be33559ec11e15da544ef67456347"
SELECTED = {"GaugePressure": 210000.0, "CarcassTemperature": 348.15,
            "RotationSquared": 0.0}
ORDER = ("GaugePressure", "CarcassTemperature", "RotationSquared")
NODES = 69
STRIDE = (NODES + 6) * 32


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def derive(source: bytes, prefix: bytes) -> tuple[bytes, dict]:
    if sha(source) != SOURCE_SHA or sha(prefix) != PREFIX_SHA:
        raise ValueError("Exact verified R1 source and one-point prefix required")
    if b"[LookupV2]" in prefix or b"[PatchV1]" in prefix:
        raise ValueError("One-point prefix already contains generated data")
    sections = parse_sections(source.decode("utf-8-sig"))
    axes = parse_qsa_axes(sections["QuasiStaticAnalysis"])
    counts = [len(axes[name]) for name in ORDER]
    indexes = [axes[name].index(SELECTED[name]) for name in ORDER]
    index = (indexes[0] * counts[1] + indexes[1]) * counts[2] + indexes[2]
    payload = native_bytes(decode_lookup_v2(sections["LookupV2"])["payload"])
    if len(payload) != counts[0] * counts[1] * counts[2] * STRIDE:
        raise ValueError("Original lookup length differs from QSA grid")
    record = payload[index * STRIDE:(index + 1) * STRIDE]
    patch_marker = b"[PatchV1]"
    if source.count(patch_marker) != 1:
        raise ValueError("Expected one original PatchV1 section")
    original_patch = patch_marker + source.split(patch_marker, 1)[1]
    lookup = lookup_section(record, nodes=NODES, axis_counts=(1, 1, 1)).encode("ascii")
    result = prefix + lookup + original_patch
    report = {
        "source_sha256": SOURCE_SHA,
        "onepoint_prefix_sha256": PREFIX_SHA,
        "derived_sha256": sha(result),
        "selected_axes": SELECTED,
        "original_axis_counts": counts,
        "original_axis_indexes": indexes,
        "original_record_index": index,
        "lookup_record_bytes": len(record),
        "lookup_record_sha256": sha(record),
        "lookup_checksum": checksum(record),
        "original_patch_sha256": sha(original_patch),
        "generated_payloads": "One original LookupV2 record re-encoded with checksum; original PatchV1 suffix retained byte-for-byte",
        "native_acceptance": "untested",
        "solver_convergence": "untested",
    }
    return result, report


def main() -> None:
    manifest = OUTPUT.with_suffix(OUTPUT.suffix + ".manifest.json")
    if OUTPUT.exists() or manifest.exists():
        raise FileExistsError("Refusing to overwrite existing diagnostic")
    data, report = derive(SOURCE.read_bytes(), PREFIX.read_bytes())
    OUTPUT.write_bytes(data)
    manifest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    audit = inspect(OUTPUT)
    if (not audit["lookup"]["length_matches"] or
            audit["lookup"]["checksum_stored"] != audit["lookup"]["checksum_computed"] or
            audit["lookup"]["grid_points"] != 1 or
            len(audit["lookup"]["records"]) != 1 or
            any(not case["checksum_matches"] for case in audit["patch_cases"])):
        raise ValueError("Container audit failed")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
