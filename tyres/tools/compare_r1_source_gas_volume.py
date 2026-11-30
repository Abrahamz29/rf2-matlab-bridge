"""Substitute the R1 source Runtime52 volume table in one native gas call.

The table is built from the TGM LookupV2 by build_runtime_table.py. Captured
axis policies and the incoming gas state remain explicit replay inputs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from tyres.reconstruction.runtime_source_gas_cp import source_gas_cp_records
from tyres.reconstruction.runtime_source_gas_factor import source_gas_factor
from tyres.reconstruction.tgm_input import load_tgm
import replay_native_linked_gas_coupling as linked

R1_SHA = "df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1"
MODMODE_SHA = "0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460"
AXIS_NAMES = ("GaugePressure", "CarcassTemperature", "RotationSquared")


def _packed_rows(rows):
    return b"".join(struct.pack("<52f", *row) for row in rows)


def compare(source: Path, table_path: Path, capture: Path) -> dict:
    source, table_path, capture = map(Path, (source, table_path, capture))
    model = load_tgm(source).require_valid()
    manifest = json.loads((capture / "manifest.json").read_bytes())
    table_raw = table_path.read_bytes()
    table = json.loads(table_raw)
    if model.sha256 != R1_SHA or manifest["tgm_sha256"] != R1_SHA or manifest["source_sha256"] != MODMODE_SHA:
        raise ValueError("Exact R1 TGM and ModMode capture required")
    if table["source_sha256"] != R1_SHA or table["axis_order"] != " -> ".join(AXIS_NAMES):
        raise ValueError("Source table identity/order mismatch")
    native = manifest["replay_inputs"]["decoded"]["gas_enter"]
    volume = native["volume"]
    source_rows, native_rows = table["table"], volume["table"]
    if len(source_rows) != 60 or len(native_rows) != 60 or any(len(row) != 52 for row in (*source_rows, *native_rows)):
        raise ValueError("Expected full R1 60 x 52 Runtime52 table")
    source_bytes, native_bytes = _packed_rows(source_rows), _packed_rows(native_rows)
    if source_bytes != native_bytes:
        raise ValueError("Source/native Runtime52 table differs")
    for name, axis in zip(AXIS_NAMES, volume["axes"]):
        if tuple(table["axes"][name]) != tuple(row[0] for row in axis["records"]):
            raise ValueError("Source/native volume axis differs: " + name)
    cp = source_gas_cp_records(model)
    if tuple(cp["axis"]) != tuple(map(tuple, native["cp_axis"])) or tuple(cp["values"]) != tuple(native["cp_values"]):
        raise ValueError("Source/native Cp differs")
    factor = source_gas_factor(model)["factor_1268"]
    if struct.pack("<d", factor) != struct.pack("<d", native["gas_factor"]):
        raise ValueError("Source/native gas factor differs")

    # Keep the existing epoch-checked replay intact; replace only the table
    # passed to its coefficient interpolator. This scoped patch ends at return.
    original = linked.interpolate_coefficients
    calls = []

    def source_interpolate(captured_table, axes, query):
        if _packed_rows(captured_table) != native_bytes:
            raise ValueError("Unexpected volume table in gas replay")
        calls.append(tuple(query))
        return original(source_rows, axes, query)

    with patch.object(linked, "interpolate_coefficients", source_interpolate):
        result = linked.compare(capture, source_cp=cp, source_gas_factor=factor)
    if not calls or result["gas"]["exact_fields"] != 3:
        raise ValueError("Source volume replay did not match the native gas call")
    return dict(tgm_sha256=R1_SHA, executable_sha256=MODMODE_SHA,
                source_table_sha256=hashlib.sha256(table_raw).hexdigest(),
                prepared_table_sha256=hashlib.sha256(source_bytes).hexdigest(),
                native_table_sha256=hashlib.sha256(native_bytes).hexdigest(),
                exact_table_float32=60 * 52, volume_queries=len(calls),
                source_cp_scalars=3 * len(cp["axis"]), source_gas_factor=factor,
                gas_exact_fields=result["gas"]["exact_fields"],
                gas_errors=result["gas"]["errors"],
                limitations=["Volume table is TGM LookupV2 conversion; LookupV2 generation from QSA remains separate",
                             "Volume axis and Cp boundary policies, incoming state, and contact load remain captured",
                             "One same-invocation gas call; no multistep tyre thermal trajectory"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "table", "capture"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a fresh output report")
    report = compare(args.source, args.table, args.capture)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in
                      ("exact_table_float32", "volume_queries", "gas_exact_fields", "gas_errors")}, indent=2))
