"""Build R1 diagnostic files that isolate tTool loading failures.

Variant A keeps all QSA axes and removes generated LookupV2/PatchV1 data.
Variant B additionally keeps two original values on each QSA axis.
Variant C keeps one QSA point but restores the source LookupV2/PatchV1 bytes;
its grid mismatch makes it suitable only for a native load diagnostic.
None is a validated tyre or a replacement for native load tests.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

SOURCE_SHA = "df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1"
ONEPOINT_SHA = "8b642f6b8db4c43ab1095771b571314d1a0be33559ec11e15da544ef67456347"
SOURCE = Path("tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm")
DEST = Path("tyres/scenarios/qsa_matrix_validation")
AXES = {
    "GaugePressure": [b"145000", b"210000"],
    "CarcassTemperature": [b"273.15", b"348.15"],
    "RotationSquared": [b"0", b"20400"],
}
EXPECTED_COUNTS = {"GaugePressure": 5, "CarcassTemperature": 3, "RotationSquared": 4}
AXIS = re.compile(rb"^(GaugePressure|CarcassTemperature|RotationSquared)=(.*)$")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def derive(source: bytes, *, reduced_axes: bool) -> bytes:
    if digest(source) != SOURCE_SHA:
        raise ValueError("Exact R1 source required")
    if b"[LookupV2]" not in source or b"[PatchV1]" not in source:
        raise ValueError("Expected both generated source sections")
    prefix = source.split(b"[LookupV2]", 1)[0]
    section = b""
    seen = {name: 0 for name in EXPECTED_COUNTS}
    kept = {name: [] for name in EXPECTED_COUNTS}
    output = []
    for line in prefix.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith(b"[") and stripped.endswith(b"]"):
            section = stripped[1:-1]
        if section == b"QuasiStaticAnalysis":
            match = AXIS.match(stripped)
            if match:
                name = match.group(1).decode("ascii")
                value = match.group(2)
                seen[name] += 1
                if reduced_axes and value not in AXES[name]:
                    continue
                kept[name].append(value)
        output.append(line)
    if seen != EXPECTED_COUNTS:
        raise ValueError(f"Unexpected source QSA axes: {seen}")
    for name, values in kept.items():
        expected = AXES[name] if reduced_axes else None
        if expected is not None and values != expected:
            raise ValueError(f"Unexpected retained {name} values")
    result = b"".join(output)
    if b"[LookupV2]" in result or b"[PatchV1]" in result:
        raise ValueError("Generated payload survived")
    return result


def main() -> None:
    source = SOURCE.read_bytes()
    DEST.mkdir(parents=True, exist_ok=True)
    for label, reduced in (("r1_axes_full_nolookup", False), ("r1_axes_2x2x2_nolookup", True)):
        output = DEST / f"{label}.tgm"
        manifest = DEST / f"{label}.tgm.manifest.json"
        if output.exists() or manifest.exists():
            raise FileExistsError(f"Refusing to overwrite {label}")
        data = derive(source, reduced_axes=reduced)
        report = {
            "source_sha256": SOURCE_SHA,
            "derived_sha256": digest(data),
            "variant": label,
            "qsa_axes": "2x2x2 original source values" if reduced else "all original source values",
            "generated_payloads": "LookupV2 and PatchV1 removed",
            "native_acceptance": "untested",
        }
        output.write_bytes(data)
        manifest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"{output}: {report['derived_sha256']}")
    onepoint = (DEST / "r1_210k_348k_0omega.tgm").read_bytes()
    if digest(onepoint) != ONEPOINT_SHA or b"[LookupV2]" in onepoint:
        raise ValueError("Exact one-point prefix required")
    marker = b"[LookupV2]"
    payload = marker + source.split(marker, 1)[1]
    output = DEST / "r1_onepoint_original_payload.tgm"
    manifest = DEST / "r1_onepoint_original_payload.tgm.manifest.json"
    if output.exists() or manifest.exists():
        raise FileExistsError("Refusing to overwrite one-point payload variant")
    data = onepoint + payload
    report = {
        "source_sha256": SOURCE_SHA,
        "onepoint_prefix_sha256": ONEPOINT_SHA,
        "derived_sha256": digest(data),
        "qsa_axes": {"GaugePressure": [210000], "CarcassTemperature": [348.15],
                     "RotationSquared": [0]},
        "generated_payloads": "Original LookupV2/PatchV1 suffix retained byte-for-byte; grid dimensions intentionally inconsistent for load-only diagnostic",
        "native_acceptance": "untested",
        "solver_use": "prohibited: load-only diagnostic",
    }
    output.write_bytes(data)
    manifest.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{output}: {report['derived_sha256']}")


if __name__ == "__main__":
    main()
