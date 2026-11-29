"""Offline provenance check for the 72 runtime segment angle pairs.

Reads saved producer-input snapshots and the retained ModMode PE. It never
attaches to or launches the game. Only the first pair in each 48-byte record
is consumed by the per-step segment writer at 0x14098f150.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct


ROOT = Path(__file__).resolve().parents[2]
PE = ROOT / "tyres/output/reconstruction/modmode-runtime/modmode.analysis.pe"
CAPTURES = tuple(
    ROOT / "tyres/output/reconstruction" / name / "producer_input.bin"
    for name in (
        "r1-native-segment-producer-20261129",
        "r1-native-segment-producer-v2-20261129",
        "r1-native-segment-producer-v3-20261129",
    )
)
IMAGE_BASE = 0x140000000
TWO_PI_VA = 0x14100B1E0
INV_72_VA = 0x14100A9C8
HALF_VA = 0x14100AE50
TABLE_OFFSET = 224
TABLE_SIZE = 72 * 48


def pe_double(data, va):
    header = struct.unpack_from("<I", data, 0x3C)[0]
    count = struct.unpack_from("<H", data, header + 6)[0]
    optional_size = struct.unpack_from("<H", data, header + 20)[0]
    section_start = header + 24 + optional_size
    rva = va - IMAGE_BASE
    for index in range(count):
        entry = section_start + index * 40
        raw_size, raw_start = struct.unpack_from("<II", data, entry + 16)
        section_rva = struct.unpack_from("<I", data, entry + 12)[0]
        if section_rva <= rva < section_rva + raw_size:
            return struct.unpack_from("<d", data, raw_start + rva - section_rva)[0]
    raise ValueError(f"VA {va:#x} is outside PE raw section bytes")


def compare(pe_path=PE, captures=CAPTURES):
    pe = pe_path.read_bytes()
    two_pi = pe_double(pe, TWO_PI_VA)
    inverse_72 = pe_double(pe, INV_72_VA)
    half = pe_double(pe, HALF_VA)
    reports = []
    first_table = None
    for path in captures:
        blob = path.read_bytes()
        if len(blob) < TABLE_OFFSET + TABLE_SIZE:
            raise ValueError(f"Incomplete angle table in {path}")
        table = blob[TABLE_OFFSET:TABLE_OFFSET + TABLE_SIZE]
        if first_table is None:
            first_table = table
        mismatches = []
        for i in range(72):
            native_sin, native_cos = struct.unpack_from("<dd", table, i * 48)
            # 9ae500..9ae518: CVTSI2SD, MULSD 2*pi, MULSD 1/72.
            angle = (float(i) * two_pi) * inverse_72
            for kind, native, local in (
                ("sin", native_sin, math.sin(angle)),
                ("cos", native_cos, math.cos(angle)),
            ):
                if struct.pack("<d", native) != struct.pack("<d", local):
                    mismatches.append({"index": i, "component": kind,
                                       "native_hex": native.hex(),
                                       "python_hex": local.hex()})
        reports.append({"path": str(path), "table_sha256": hashlib.sha256(table).hexdigest(),
                        "same_table_as_first": table == first_table,
                        "exact_main_components": 144 - len(mismatches),
                        "mismatches": mismatches})
    return {"pe_sha256": hashlib.sha256(pe).hexdigest(),
            "native_constants_hex": {"two_pi": two_pi.hex(),
                                     "inverse_72": inverse_72.hex(), "half": half.hex()},
            "main_pair_offsets_per_record": [0, 8],
            "record_stride_bytes": 48,
            "captures": reports}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pe", type=Path, default=PE)
    parser.add_argument("captures", type=Path, nargs="*", default=CAPTURES)
    args = parser.parse_args()
    print(json.dumps(compare(args.pe, args.captures), indent=2))
