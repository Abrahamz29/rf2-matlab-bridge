"""Keep one exact Sport225 legacy LookupData record for a native QSA probe.

The installed ModMode legacy loader consumes Bin words by the declared grid
length and does not read the legacy Checksum line (0x1409a6550). This tool
omits that source checksum after selecting one record. It does not calculate
new tyre behavior or assert that the resulting QSA run converges.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tgm_container_schema import compact_legacy, inspect, native_bytes
from tgm_lookup_extract import decode_lookup_data, parse_qsa_axes, parse_sections


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "tyres/cache/tgm/BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm"
OUTPUT = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"
SOURCE_SHA = "aad9761f60301472fd6159acea918b78a67cdbcebe75b6a7e684beb973542171"
AXES = {"GaugePressure": 234100.0, "CarcassTemperature": 353.15,
        "RotationSquared": 0.0}
ORDER = tuple(AXES)
NODES = 49
LEGACY_STRIDE = 192 + NODES * 320
COMPACT_STRIDE = 192 + NODES * 32


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def derive(source: bytes) -> tuple[bytes, dict]:
    if sha(source) != SOURCE_SHA:
        raise ValueError("Exact Sport225 source required")
    text = source.decode("utf-8-sig")
    sections = parse_sections(text)
    axes = parse_qsa_axes(sections["QuasiStaticAnalysis"])
    counts = [len(axes[name]) for name in ORDER]
    indices = [axes[name].index(AXES[name]) for name in ORDER]
    index = (indices[0] * counts[1] + indices[1]) * counts[2] + indices[2]
    info = decode_lookup_data(sections["LookupData"])
    payload = native_bytes(info["payload"])
    if info["version"] != "1.103" or len(payload) != LEGACY_STRIDE * counts[0] * counts[1] * counts[2]:
        raise ValueError("Unexpected Sport225 legacy payload")
    record = payload[index * LEGACY_STRIDE:(index + 1) * LEGACY_STRIDE]

    # Preserve every non-axis source line byte-for-byte up to LookupData.
    marker = b"[LookupData]"
    if source.count(marker) != 1:
        raise ValueError("One legacy section required")
    prefix, _ = source.split(marker, 1)
    rows = prefix.splitlines(keepends=True)
    selected = {name: False for name in ORDER}
    filtered: list[bytes] = []
    in_qsa = False
    for row in rows:
        stripped = row.strip()
        if stripped == b"[QuasiStaticAnalysis]":
            in_qsa = True
        elif stripped.startswith(b"["):
            in_qsa = False
        key = stripped.split(b"=", 1)[0].decode("ascii", errors="ignore")
        if in_qsa and key in AXES:
            if not selected[key]:
                filtered.append(f"{key}={AXES[key]:g}\n".encode("ascii"))
                selected[key] = True
            continue
        filtered.append(row)
    if not all(selected.values()):
        raise ValueError("Missing QSA axis in source prefix")

    # The legacy Bin text represents uint32 values in big-endian hex, while
    # ModMode sscanf writes each parsed uint32 in little-endian memory.
    encoded = b"".join(record[i:i+4][::-1].hex().encode("ascii") for i in range(0, len(record), 4))
    lines = [b"Bin=" + encoded[i:i+128] + b"\n" for i in range(0, len(encoded), 128)]
    result = b"".join(filtered) + marker + b"\nVersion=1.103\n" + b"".join(lines)
    report = {
        "source_sha256": SOURCE_SHA, "derived_sha256": sha(result),
        "selected_axes": AXES, "original_axis_counts": counts,
        "original_axis_indices": indices, "original_record_index": index,
        "legacy_record_bytes": len(record), "legacy_record_sha256": sha(record),
        "compact_record_sha256": sha(compact_legacy(record, NODES, 1, 1.103)),
        "legacy_checksum": "omitted: ModMode legacy Bin loader ignores Checksum",
        "native_load": "untested", "qsa_convergence": "untested",
    }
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
            audit["lookup"]["grid_points"] != 1 or
            len(audit["lookup"]["records"]) != 1):
        raise ValueError("Derived legacy container failed shape audit")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
