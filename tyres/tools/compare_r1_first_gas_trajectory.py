"""Replay the first linked R1 gas update from its same-process phase packets.

The prepared volume table is reconstructed from the pinned TGM's stored
LookupV2; this recorder did not itself capture that table's allocation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.gas_state import GasState
from tyres.reconstruction.lookup_runtime import Axis, interpolate_coefficients
from tyres.reconstruction.runtime_gas_pressure import PreparedGasCp, update_gas_pressure
from tyres.reconstruction.runtime_source_gas_cp import source_gas_cp_records
from tyres.reconstruction.runtime_source_gas_factor import source_gas_factor
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.capture_r1_first_thermal_trajectory import validate_directory

R1 = ROOT / "tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm"
TABLE = ROOT / "tyres/output/reconstruction/r1-runtime-table-source-overlay-20261130.json"
CAPTURE = ROOT / "tyres/output/reconstruction/r1-first-thermal-trajectory-20261201-run1"
R1_SHA = "df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1"
EXE_SHA = "0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460"
TABLE_SHA = "5d67224e44ae3380a66e39876ebee5646e3d008f01aa671c243ec0ba548b3518"
AXES = ("GaugePressure", "CarcassTemperature", "RotationSquared")


def _bits(value: float) -> bytes:
    return struct.pack("<d", value)


def compare(capture: Path = CAPTURE, source: Path = R1, table_path: Path = TABLE) -> dict:
    capture, source, table_path = map(Path, (capture, source, table_path))
    before = json.loads((capture / "before.json").read_text(encoding="utf-8"))
    model = load_tgm(source).require_valid()
    if model.sha256 != R1_SHA or before["source_sha256"] != EXE_SHA:
        raise ValueError("Pinned TGM/executable identity changed")
    manifest = validate_directory(capture, before, R1_SHA)
    if manifest["status"] != "captured" or len(manifest["records"]) != 25:
        raise ValueError("First linked trajectory packet gate")
    saved_manifest = json.loads((capture / "manifest.json").read_text(encoding="utf-8"))
    if (saved_manifest["source_sha256"] != EXE_SHA or
            saved_manifest["target_tgm_sha256"] != R1_SHA or
            saved_manifest["records"] != manifest["records"]):
        raise ValueError("Saved first-step manifest differs from validated packets")
    table_doc = json.loads(table_path.read_text(encoding="utf-8"))
    if (table_doc["source_sha256"] != R1_SHA or
            table_doc["axis_order"] != " -> ".join(AXES)):
        raise ValueError("Source table identity/order")
    rows = table_doc["table"]
    packed = b"".join(struct.pack("<52f", *row) for row in rows)
    if len(rows) != 60 or hashlib.sha256(packed).hexdigest() != TABLE_SHA:
        raise ValueError("Previously native-verified full R1 volume table")

    def packet(index: int) -> tuple[dict, bytes]:
        meta = json.loads((capture / f"{index:03d}.json").read_text(encoding="utf-8"))
        return meta, (capture / f"{index:03d}.bin").read_bytes()

    initial_meta, initial_raw = packet(17)
    gas_meta, gas_raw = packet(22)
    exit_meta, exit_raw = packet(23)
    if [(m["phase"], m["edge"]) for m in (initial_meta, gas_meta, exit_meta)] != [
            ("runtime", "enter"), ("runtime_gas", "enter"), ("runtime_gas", "leave")]:
        raise ValueError("First runtime/gas phase order")
    initial, gas, final = (raw[:0x1408] for raw in (initial_raw, gas_raw, exit_raw))
    d = lambda raw, offset: struct.unpack_from("<d", raw, offset)[0]
    cp_axis_range, cp_values_range = gas_meta["ranges"][7:9]
    cp_axis_raw = gas_raw[cp_axis_range["offset"]:cp_axis_range["offset"]+cp_axis_range["size"]]
    cp_value_raw = gas_raw[cp_values_range["offset"]:cp_values_range["offset"]+cp_values_range["size"]]
    count = len(cp_value_raw) // 8
    source_cp = source_gas_cp_records(model)
    source_cp_raw = b"".join(struct.pack("<2d", *row) for row in source_cp["axis"])
    source_values_raw = struct.pack("<" + str(count) + "d", *source_cp["values"])
    if source_cp_raw != cp_axis_raw or source_values_raw != cp_value_raw:
        raise ValueError("TGM Cp samples differ from same-step native vectors")
    cp_policy = struct.unpack_from("<4f", gas, 0x1288)
    cp = PreparedGasCp(source_cp["axis"], source_cp["values"], cp_policy)
    source_factor = source_gas_factor(model)["factor_1268"]
    if _bits(source_factor) != _bits(d(gas, 0x1268)):
        raise ValueError("TGM gas factor differs from same-step native field")

    axes = []
    descriptors = []
    for name, offset in zip(AXES, (0x1130, 0x1158, 0x1180)):
        begin, end, capacity = struct.unpack_from("<3Q", gas, offset)
        values = tuple(table_doc["axes"][name])
        policy = struct.unpack_from("<4f", gas, offset + 24)
        if (end - begin != 16 * len(values) or begin >= end or
                capacity < end or policy != (1., 0., 1., 1.)):
            raise ValueError("Current runtime volume descriptor dimensions/policy")
        axes.append(Axis(values, *policy))
        descriptors.append({"axis": name, "count": len(values), "policy": policy})
    if struct.unpack_from("<I", gas, 0x11a8)[0] != 7:
        raise ValueError("Current runtime volume node count")
    omega = struct.unpack_from("<3d", initial, 0xef0)
    rotation = (omega[0] * omega[0] + omega[1] * omega[1]) + omega[2] * omega[2]
    state = GasState(*(d(gas, off) for off in (0x12b0, 0x12b8, 0x12c0, 0x12c8)))
    queries = []

    def coefficients(p: float, t: float, w: float):
        queries.append((p, t, w))
        return interpolate_coefficients(rows, axes, (p, t, w))

    result = update_gas_pressure(
        state, thermal_enabled=bool(gas[0x13d0]), cp=cp,
        gas_factor_1268=source_factor, carcass_temperature=d(gas, 0x12d0),
        rotation_squared=rotation, contact_normal_load=d(gas, 0x12d8),
        volume_coefficients=coefficients)
    predicted = (result.state.volume_m3, result.state.amount_mol,
                 result.state.temperature_k, result.state.absolute_pressure_pa)
    native = tuple(d(final, off) for off in (0x12b0, 0x12b8, 0x12c0, 0x12c8))
    comparison = tuple({"field": field, "predicted": a, "native": b,
                        "error": a - b, "bitwise_equal": _bits(a) == _bits(b)}
                       for field, a, b in zip(("volume_m3", "amount_mol", "temperature_k", "absolute_pressure_pa"),
                                              predicted, native))
    return {"executable_sha256": EXE_SHA, "tgm_sha256": R1_SHA,
            "capture_directory": str(capture), "source_volume_table_sha256": TABLE_SHA,
            "source_cp_scalars_exact": count * 3, "source_factor_exact": True,
            "volume_descriptors": descriptors, "cp_policy_captured": cp_policy,
            "old_rotation_squared": rotation, "gas_entry_state": state.__dict__,
            "carcass_temperature_captured": d(gas, 0x12d0),
            "contact_normal_load_captured": d(gas, 0x12d8),
            "queries": len(queries), "gas_comparison": comparison,
            "exact_gas_fields": sum(row["bitwise_equal"] for row in comparison),
            "limitations": ["The 60x52 source volume table was validated against a separate native R1 invocation, not captured by this 25-packet recorder.",
                            "Current axis descriptors and policies are captured, but their pointed-to axis record payloads are not; source TGM axes are used.",
                            "Incoming gas state, old rigid angular velocity, carcass temperature and contact load come from the same native step.",
                            "No contact heat or runtime thermal sector occurs in this first step; this does not establish a source-only multistep thermal trajectory."]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, default=CAPTURE)
    parser.add_argument("--source", type=Path, default=R1)
    parser.add_argument("--table", type=Path, default=TABLE)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = compare(args.capture, args.source, args.table)
    if args.out:
        if args.out.exists():
            parser.error("Fresh output path required")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"exact_gas_fields": report["exact_gas_fields"],
                      "gas_comparison": report["gas_comparison"]}, indent=2))


if __name__ == "__main__":
    main()
