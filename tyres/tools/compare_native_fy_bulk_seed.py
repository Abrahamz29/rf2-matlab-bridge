"""Audit selected native first-Fy bulk cells against source-prepared cells.

The native capture contains 15 of 14,280 cells at force entry and post-bulk.
This tool compares all represented non-pointer doubles and the cell topology.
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

from capture_rf2_fy_bulk_seed import CELL_INDICES, CELL_STRIDE, split_packet, validate_directory
from compare_native_fy_force_stages import used_profile_fields_match
from compare_native_fy_trajectory import read_phase, replay_steps, vector_difference
from tgm_input import load_tgm
from tyres.reconstruction.qsa_bulk import update_hex_rotations
from tyres.reconstruction.qsa_force_assembly import assemble_forces
from tyres.reconstruction.qsa_initialization import bulk_cells
from tyres.reconstruction.qsa_preparation import source_bulk_groups


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _native_ranges(folder: Path, phase: str, before: dict):
    meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
    raw = (folder / f"{phase}.bin").read_bytes()
    split_packet(meta, raw, before, phase)
    return meta, raw


def _cell_bytes(cell) -> bytes:
    values = [v for point in cell.reference_positions for v in point]
    values.append(cell.thermal_scale)
    for record in cell.tetra_records:
        values.extend(record.rotation)
        values.extend(v for point in record.gradients for v in point)
        values.extend((record.lambda_scaled, record.mu_scaled))
        values.extend(v for point in record.geometry_map for v in point)
    if len(values) != (CELL_STRIDE - 0x40) // 8:
        raise ValueError("Unexpected reconstructed bulk-cell layout")
    return struct.pack(f"<{len(values)}d", *values)


def _compare_words(expected: bytes, actual: bytes) -> dict:
    if len(expected) != len(actual) or len(expected) % 8:
        raise ValueError("Mismatched bulk-cell word lengths")
    count = len(expected) // 8
    mismatches = []
    max_abs = 0.0
    for index in range(count):
        x, y = struct.unpack_from("<d", expected, 8 * index)[0], struct.unpack_from("<d", actual, 8 * index)[0]
        if expected[8 * index:8 * index + 8] != actual[8 * index:8 * index + 8]:
            delta = abs(x - y)
            max_abs = max(max_abs, delta)
            mismatches.append({"byte_offset": 0x40 + 8 * index, "expected": x, "native": y, "abs": delta})
    return {"exact_words": count - len(mismatches), "words": count,
            "max_abs": max_abs, "first_mismatches": mismatches[:12],
            "mismatch_count": len(mismatches)}


def compare(folder: Path, tgm: Path, virgin: Path | None = None) -> dict:
    folder, tgm = Path(folder), Path(tgm)
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if _sha(tgm.read_bytes()) != manifest["tgm_sha256"] or before["source_sha256"] != manifest["source_sha256"]:
        raise ValueError("Capture/source identity mismatch")
    validate_directory(folder, before)
    entry_meta, entry_raw = _native_ranges(folder, "entry", before)
    post_meta, post_raw = _native_ranges(folder, "post_bulk", before)
    _, header, rows, _, _ = read_phase(folder, "entry")
    positions = tuple(tuple(row[6:9]) for row in rows)
    temperature = struct.unpack_from("<d", header, 0x60)[0]
    section_count = struct.unpack_from("<I", header, 0x11c)[0]
    layer_count = struct.unpack_from("<I", header, 0x118)[0]
    if (section_count, layer_count, len(rows)) != (210, 2, 28980):
        raise ValueError("Unexpected R1 geometry")
    model = load_tgm(tgm).require_valid()
    groups, _ = source_bulk_groups(model, positions, temperature=temperature,
                                   sections=section_count, layers=layer_count)
    by_nodes = {cell.nodes: cell for group in groups for cell in group}
    expected_topology = bulk_cells(profile_count=69, section_count=210, layer_count=2)
    phases = {}
    for phase, meta, raw in (("entry", entry_meta, entry_raw), ("post_bulk", post_meta, post_raw)):
        cells = []
        for index in CELL_INDICES:
            item = next(item for item in meta["ranges"] if item["label"] == f"bulk_{index}")
            native = raw[item["offset"]:item["offset"] + item["size"]]
            native_begin = struct.unpack_from("<Q", header, 0x150)[0]
            native_nodes = tuple((pointer - native_begin) // 0xb0 for pointer in struct.unpack_from("<8Q", native))
            if native_nodes != expected_topology[index]:
                raise ValueError(f"Bulk topology differs at {index}")
            cell = by_nodes[native_nodes]
            if phase == "post_bulk":
                cell = type(cell)(cell.nodes, cell.reference_positions, cell.thermal_scale,
                                  update_hex_rotations(tuple(positions[i] for i in cell.nodes), cell.tetra_records))
            prediction = _cell_bytes(cell)
            comparison = _compare_words(prediction, native[0x40:])
            cells.append({"index": index, "native_sha256": _sha(native),
                          "predicted_payload_sha256": _sha(prediction), **comparison})
        phases[phase] = {"raw_sha256": meta["sha256"], "cells": cells,
                         "exact_words": sum(c["exact_words"] for c in cells),
                         "words": sum(c["words"] for c in cells)}
    report = {"identity": {"source_sha256": manifest["source_sha256"],
                          "tgm_sha256": manifest["tgm_sha256"],
                          "manifest_sha256": _sha((folder / "manifest.json").read_bytes())},
            "phases": phases,
            "limits": f"{len(CELL_INDICES)} selected bulk cells; native dynamics supplied"}
    if virgin is not None:
        virgin = Path(virgin)
        virgin_manifest = json.loads((virgin / "manifest.json").read_text(encoding="utf-8"))
        if any(virgin_manifest[key] != manifest[key] for key in ("source_sha256", "tgm_sha256")):
            raise ValueError("Virgin and bulk capture source identities differ")
        _, vh, _, _, vranges = read_phase(virgin, "start")
        if not used_profile_fields_match(vranges["profile"], read_phase(folder, "entry")[4]["profile"]):
            raise ValueError("Native profile records differ across virgin runs")
        if any(vh[o:o + 8] != header[o:o + 8] for o in
               (0x8, 0x10, 0x38, 0x48, 0x60, 0x68, 0x70, 0x78, 0x80,
                0x90, 0x98, 0xa0, 0xb0, 0xb8, 0xc0, 0xc8, 0xd0, 0xd8,
                0xe0, 0xe8, 0xf0, 0x130, 0x138, 0x140, 0x268)):
            raise ValueError("Native force controls differ across virgin runs")
        native_post = read_phase(folder, "post_bulk")[2]
        native_final = read_phase(folder, "final")[2]
        virgin_final = read_phase(virgin, "after1")[2]
        report["native_final_vs_virgin_after1"] = vector_difference(
            tuple(tuple(row[:3]) for row in native_final),
            tuple(tuple(row[:3]) for row in virgin_final))
        force_result = {}

        def force_callback(ordinal, state, inputs, gas):
            if ordinal != 1:
                raise ValueError("First-step force callback only")
            if state.positions != positions or any(value != 0.0 for row in state.velocities for value in row):
                raise ValueError("Virgin and bulk-capture entry states differ")
            assembled = assemble_forces(
                positions, state.velocities, state.masses,
                bulk_groups=groups,
                plane_offset=struct.unpack_from("<d", header, 0x88)[0],
                patch_force=struct.unpack_from("<2d", header, 0xb8),
                width_parameter=struct.unpack_from("<d", header, 0xb0)[0],
                inner_pressure=gas.pressure_pa,
                refresh_rotations=True,
                capture_stages=True,
                **inputs,
            )
            force_result["post_bulk"] = vector_difference(
                assembled.stages["bulk_color_7"], tuple(tuple(row[:3]) for row in native_post))
            force_result["final"] = vector_difference(
                assembled.forces, tuple(tuple(row[:3]) for row in native_final))

        replay_steps(virgin, tgm, 1, before_step=force_callback)
        report["force_comparison"] = force_result
        report["limits"] += "; force controls from separate verified virgin R1 run"
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture", type=Path)
    p.add_argument("tgm", type=Path)
    p.add_argument("--virgin", type=Path)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Fresh output path required")
    result = compare(args.capture, args.tgm, args.virgin)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"cells": {phase: {"exact_words": row["exact_words"], "words": row["words"]}
                                for phase, row in result["phases"].items()},
                      "force": result.get("force_comparison"),
                      "native_final_cross_run": result.get("native_final_vs_virgin_after1")}, indent=2))


if __name__ == "__main__":
    main()
