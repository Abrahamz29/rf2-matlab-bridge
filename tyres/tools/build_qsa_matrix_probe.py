"""Derive a one-grid-point diagnostic R1 TGM without lookup payloads.

This changes only the three QSA axis lists in a hash-pinned R1 source. The
existing lookup/patch payloads are removed because they belong to the
original 5x3x4 grid. A live tTool load/convergence check remains required.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re


SOURCE_SHA = "df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1"
SELECTED = {"GaugePressure": "210000", "CarcassTemperature": "348.15", "RotationSquared": "0"}
AXIS = re.compile(r"^(GaugePressure|CarcassTemperature|RotationSquared)=(.*)$")
SECTION = re.compile(r"^\[([^]]+)\]")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def derive(source: bytes) -> tuple[bytes, dict]:
    if sha(source) != SOURCE_SHA:
        raise ValueError("Exact cached R1 source required")
    text = source.decode("utf-8-sig")
    lines = text.splitlines(keepends=True)
    if not lines or not lines[0].startswith("//[[gMa"):
        raise ValueError("Unexpected TGM signature")
    section = ""
    seen = {name: 0 for name in SELECTED}
    retained = {name: 0 for name in SELECTED}
    out = []
    lookup_found = False
    patch_found = False
    for raw in lines:
        stripped = raw.strip()
        heading = SECTION.match(stripped)
        if heading:
            section = heading[1]
            if section == "LookupV2":
                lookup_found = True
                break
        if section == "QuasiStaticAnalysis":
            match = AXIS.match(stripped)
            if match:
                name, value = match.groups()
                seen[name] += 1
                if value == SELECTED[name]:
                    retained[name] += 1
                    out.append(raw)
                continue
        out.append(raw)
    patch_found = any(SECTION.match(raw.strip()) and SECTION.match(raw.strip())[1] == "PatchV1"
                      for raw in lines)
    if not lookup_found or not patch_found or seen != {"GaugePressure": 5,
            "CarcassTemperature": 3, "RotationSquared": 4} or any(v != 1 for v in retained.values()):
        raise ValueError("Source axes or payload sections differ from verified R1")
    result = "".join(out).encode("utf-8")
    if b"[LookupV2]" in result or b"[PatchV1]" in result:
        raise ValueError("Lookup payload survived diagnostic derivation")
    report = {"source_sha256": SOURCE_SHA, "derived_sha256": sha(result),
              "selected_axes": {k: float(v) for k, v in SELECTED.items()},
              "structural_test_ids": list(range(5)),
              "changes": "Removed all nonselected QSA axis rows and original LookupV2/PatchV1 payloads; retained earlier source records byte-for-byte",
              "native_acceptance": "untested"}
    return result, report


def write_candidate(source: Path, output: Path) -> dict:
    if output.suffix.lower() != ".tgm":
        raise ValueError("Output must be a .tgm path")
    sidecar = output.with_suffix(output.suffix + ".manifest.json")
    if output.exists() or sidecar.exists():
        raise FileExistsError("Fresh candidate and sidecar paths required")
    candidate, report = derive(source.read_bytes())
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("xb") as stream:
        stream.write(candidate)
    with sidecar.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(write_candidate(args.source, args.output), indent=2))


if __name__ == "__main__":
    main()
