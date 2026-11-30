"""Retain two exact original Sport225 records for a grid-history QSA probe."""
from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from build_sport225_onepoint_legacy import (
    LEGACY_STRIDE, NODES, OUTPUT as ONEPOINT, SOURCE, SOURCE_SHA,
    sha,
)
from tgm_container_schema import compact_legacy, inspect, native_bytes
from tgm_lookup_extract import decode_lookup_data, parse_qsa_axes, parse_sections


OUTPUT = ONEPOINT.with_name("sport225_two_pressure_legacy.tgm")
AXES = {"GaugePressure": [160000.0, 234100.0],
        "CarcassTemperature": [353.15], "RotationSquared": [0.0]}
ORDER = tuple(AXES)
SOURCE_INDICES = (16, 28)


def derive(source: bytes) -> tuple[bytes, dict]:
    if sha(source) != SOURCE_SHA:
        raise ValueError("Exact Sport225 source required")
    sections = parse_sections(source.decode("utf-8-sig"))
    source_axes = parse_qsa_axes(sections["QuasiStaticAnalysis"])
    counts = [len(source_axes[key]) for key in ORDER]
    expected_indices = tuple(
        (source_axes["GaugePressure"].index(p) * counts[1] +
         source_axes["CarcassTemperature"].index(353.15)) * counts[2] +
        source_axes["RotationSquared"].index(0.0)
        for p in AXES["GaugePressure"])
    if expected_indices != SOURCE_INDICES:
        raise ValueError("Source record order changed")
    info = decode_lookup_data(sections["LookupData"])
    payload = native_bytes(info["payload"])
    if info["version"] != "1.103" or len(payload) != LEGACY_STRIDE * counts[0] * counts[1] * counts[2]:
        raise ValueError("Unexpected Sport225 source lookup")
    records = [payload[i * LEGACY_STRIDE:(i + 1) * LEGACY_STRIDE]
               for i in SOURCE_INDICES]
    compact = compact_legacy(b"".join(records), NODES, 2, 1.103)

    marker = b"[LookupData]"
    if source.count(marker) != 1:
        raise ValueError("One legacy lookup section required")
    prefix, _ = source.split(marker, 1)
    selected = {key: False for key in ORDER}
    filtered: list[bytes] = []
    in_qsa = False
    for row in prefix.splitlines(keepends=True):
        stripped = row.strip()
        if stripped == b"[QuasiStaticAnalysis]":
            in_qsa = True
        elif stripped.startswith(b"["):
            in_qsa = False
        key = stripped.split(b"=", 1)[0].decode("ascii", errors="ignore")
        if in_qsa and key in AXES:
            if not selected[key]:
                filtered.extend(f"{key}={value:g}\n".encode("ascii") for value in AXES[key])
                selected[key] = True
            continue
        filtered.append(row)
    if not all(selected.values()):
        raise ValueError("Missing QSA axis in source prefix")

    raw = b"".join(records)
    encoded = b"".join(raw[i:i + 4][::-1].hex().encode("ascii")
                       for i in range(0, len(raw), 4))
    lines = [b"Bin=" + encoded[i:i + 128] + b"\n"
             for i in range(0, len(encoded), 128)]
    result = b"".join(filtered) + marker + b"\nVersion=1.103\n" + b"".join(lines)
    report = {"source_sha256": SOURCE_SHA, "derived_sha256": sha(result),
              "axes": AXES, "source_axis_counts": counts,
              "source_record_indices": SOURCE_INDICES,
              "source_record_sha256": [sha(r) for r in records],
              "compact_lookup_sha256": sha(compact),
              "compact_target_record_sha256": sha(compact[len(compact)//2:]),
              "legacy_checksum": "omitted: ModMode legacy Bin loader ignores Checksum",
              "native_load": "untested", "qsa_convergence": "untested"}
    return result, report


def main() -> None:
    manifest = OUTPUT.with_suffix(OUTPUT.suffix + ".manifest.json")
    if OUTPUT.exists() or manifest.exists():
        raise FileExistsError("Refusing to overwrite diagnostic")
    data, report = derive(SOURCE.read_bytes())
    OUTPUT.write_bytes(data)
    manifest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    audit = inspect(OUTPUT)
    if (audit["lookup"]["format"] != "LookupData" or
            not audit["lookup"]["length_matches"] or
            audit["lookup"]["grid_points"] != 2 or
            len(audit["lookup"]["records"]) != 2):
        raise ValueError("Derived legacy container failed shape audit")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
