"""Audit the stored R1 PatchV1-to-LookupV2 volume blend at every grid point.

This validates serialization arithmetic from *stored* PatchR cases. It does
not generate those cases from TGM geometry or prove their physical accuracy.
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

from tgm_container_schema import inspect
from tgm_lookup_extract import parse_qsa_axes, parse_sections
from tyres.reconstruction.qsa_volume import VolumeCase, lookup_volume_coefficients


R1 = ROOT / "tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm"
R1_SHA256 = "df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1"
CASE_NAMES = ("MID", "LGP", "HGP", "LCT", "HCT", "LRS", "HRS")
AXES = ("GaugePressure", "CarcassTemperature", "RotationSquared")


def audit(source: Path = R1) -> dict:
    raw = source.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != R1_SHA256:
        raise ValueError("Exact retained R1 TGM required")
    decoded = inspect(source)
    lookup = decoded["lookup"]
    patch = decoded["patch_cases"]
    axes = parse_qsa_axes(parse_sections(raw.decode("utf-8", errors="replace"))[
        "QuasiStaticAnalysis"])
    shape = tuple(len(axes[name]) for name in AXES)
    if (lookup["format"] != "LookupV2" or lookup["nodes"] != 69 or
            not lookup["length_matches"] or
            lookup["checksum_stored"] != lookup["checksum_computed"] or
            shape != (5, 3, 4) or len(lookup["records"]) != 60 or
            tuple(case["name"] for case in patch[:7]) != CASE_NAMES or
            len(patch) != 11 or not all(case["checksum_matches"] for case in patch)):
        raise ValueError("R1 lookup/PatchV1 identity or checksum")

    cases = []
    for case in patch[:7]:
        values = case["r_f64"]
        if values is None or len(values) != 16:
            raise ValueError("Four volume coefficients in 16-double PatchR required")
        cases.append(VolumeCase(*values[2:5], tuple(values[10:14])))

    exact = [0, 0, 0, 0]
    max_abs = [0.0, 0.0, 0.0, 0.0]
    first_mismatch = None
    selections = {}
    for index, record in enumerate(lookup["records"]):
        ip, remainder = divmod(index, shape[1] * shape[2])
        it, ir = divmod(remainder, shape[2])
        query = (axes[AXES[0]][ip], axes[AXES[1]][it], axes[AXES[2]][ir])
        stored = tuple(record["header_f64"][8:12])
        computed = lookup_volume_coefficients(cases, query, stored[0])
        reproduced = computed["header8_11"]
        for step in computed["steps"]:
            key = f"{step['axis']}:{step['case_index']}"
            selections[key] = selections.get(key, 0) + 1
        for field, (actual, expected) in enumerate(zip(stored, reproduced)):
            if struct.pack("<d", actual) == struct.pack("<d", expected):
                exact[field] += 1
            else:
                max_abs[field] = max(max_abs[field], abs(actual - expected))
                if first_mismatch is None:
                    first_mismatch = {"record_index": index, "grid_index": (ip, it, ir),
                                      "field": 8 + field, "stored": actual,
                                      "reproduced": expected}
    return {"source": str(source.resolve()), "source_sha256": sha,
            "grid_shape": shape, "grid_axis_order": AXES,
            "patch_case_order": CASE_NAMES,
            "lookup_checksum": lookup["checksum_computed"],
            "patch_checksums_valid": len(patch),
            "header8_preserved_exact": exact[0],
            "generated_header9_11_exact": sum(exact[1:]),
            "generated_header9_11_total": len(lookup["records"]) * 3,
            "per_field_exact": exact, "per_field_max_abs": max_abs,
            "selected_cases": selections,
            "first_mismatch": first_mismatch,
            "scope": "Stored seven PatchR volume coefficients -> stored LookupV2 header9..11; no independently generated Patch tests, QSA equilibrium or physical tyre validation"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=R1)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = audit(args.source)
    if args.out is not None:
        if args.out.exists():
            parser.error("Fresh output path required")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                            encoding="utf-8")
    print(json.dumps({key: result[key] for key in
                      ("generated_header9_11_exact", "generated_header9_11_total",
                       "first_mismatch")}, indent=2))


if __name__ == "__main__":
    main()
