"""Compare the native step-512 rotation refresh with source update_hex_rotations.

Current positions and post-refresh prepared cells are same-call native inputs.
No preceding trajectory or final Patch equilibrium is inferred.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_qsa_matrix import digest, save_json
from capture_rf2_sport_patch_rotation_refresh import (
    CELL_COUNT, CELL_SIZE, CHUNK_CELLS, validate_packets,
)
from compare_sport_patch_first_force import _vectors
from compare_sport_step538_bulk_history import _cell, _Stats
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.qsa_bulk import update_hex_rotations
from tyres.reconstruction.qsa_initialization import bulk_cells
from tyres.reconstruction.qsa_preparation import source_bulk_groups
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.tgm_input import load_tgm


def compare(folder: Path, tgm: Path, *, sse_helper: Path | None = None) -> dict:
    folder, tgm = Path(folder), Path(tgm)
    before = json.loads((folder/"before.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    saved = json.loads((folder/"observation.json").read_text(encoding="utf-8"))
    observed = validate_packets(folder, before)
    if (observed != saved or manifest["step"] != 512 or
            manifest["source_sha256"] != before["source_sha256"] or
            manifest["tgm_sha256"] != before["tgm_sha256"] or
            digest(tgm.read_bytes()) != manifest["tgm_sha256"] or
            manifest["packet_sha256"] != {p["name"]: p["sha256"] for p in observed["packets"]}):
        raise ValueError("Rotation-refresh manifest/source identity")
    pre = (folder/"pre.bin").read_bytes()
    post = (folder/"post.bin").read_bytes()
    positions = _vectors(pre[0x2a0:], 0x30)
    if (positions != _vectors(post[0x2a0:], 0x30) or
            _vectors(pre[0x2a0:], 0x18) != _vectors(post[0x2a0:], 0x18)):
        raise ValueError("Bulk refresh changed node positions/velocities")
    temperature = struct.unpack_from("<d", pre, 0x60)[0]
    model = load_tgm(tgm).require_valid()
    source_state = initialize_source(model, temperature=temperature)
    source_groups, _ = source_bulk_groups(model, source_state["positions"],
                                          temperature=temperature, sections=122, layers=2)
    source_cells = {tuple(c.nodes): c for group in source_groups for c in group}
    expected_nodes = tuple(bulk_cells(profile_count=49, section_count=122, layer_count=2))
    if len(source_cells) != CELL_COUNT or len(expected_nodes) != CELL_COUNT:
        raise ValueError("Rotation-refresh source cell count")
    chunks = tuple((folder/f"cells-{i:02d}.bin").read_bytes()
                   for i in range((CELL_COUNT+CHUNK_CELLS-1)//CHUNK_CELLS))
    state_base = int(observed["state_begin"], 16)
    rotation = _Stats()
    geometry = _Stats()
    reference = _Stats()
    thermal = _Stats()
    fallback = []
    rsqrtss = load_rsqrtss(sse_helper) if sse_helper is not None else None
    for index, nodes in enumerate(expected_nodes):
        chunk, offset = divmod(index, CHUNK_CELLS)
        raw = chunks[chunk][offset*CELL_SIZE:(offset+1)*CELL_SIZE]
        native_nodes, native_reference, native_thermal, native_records = _cell(raw, state_base, nodes)
        source = source_cells[nodes]
        for component, (a, b) in enumerate(zip(
                (x for row in native_reference for x in row),
                (x for row in source.reference_positions for x in row))):
            reference.add(f"cell={index},component={component}", a, b)
        thermal.add(f"cell={index}", native_thermal, source.thermal_scale)
        for t, (native_record, source_record) in enumerate(zip(native_records, source.tetra_records)):
            for component, (a, b) in enumerate(zip(
                    (x for row in native_record.geometry_map for x in row),
                    (x for row in source_record.geometry_map for x in row))):
                geometry.add(f"cell={index},tetra={t},component={component}", a, b)
        try:
            updated = update_hex_rotations([positions[i] for i in native_nodes],
                                           native_records, rsqrtss=rsqrtss)
        except NotImplementedError:
            fallback.append(index)
            continue
        for t, (predicted, actual) in enumerate(zip(updated, native_records)):
            for component, (a, b) in enumerate(zip(predicted.rotation, actual.rotation)):
                rotation.add(f"cell={index},tetra={t},component={component}", a, b)
    return {"identity": {"step": 512, "manifest_sha256": digest((folder/"manifest.json").read_bytes()),
                          "source_sha256": manifest["source_sha256"],
                          "tgm_sha256": manifest["tgm_sha256"]},
            "source_static_fields": {"reference_position": reference.report(),
                                     "thermal_scale": thermal.report(),
                                     "geometry_map": geometry.report()},
            "rotation_refresh": rotation.report(),
            "uncomputed_inverted_cells": fallback,
            "sse_helper_sha256": digest(Path(sse_helper).read_bytes()) if sse_helper else None,
            "scope": "One same-call step-512 refresh from native current positions and native prepared cells"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--sse-helper", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError("Fresh comparison output required")
    result = compare(args.folder, args.tgm, sse_helper=args.sse_helper)
    save_json(args.out, result)
    print(json.dumps({"rotation_refresh": result["rotation_refresh"],
                      "uncomputed_inverted_cells": len(result["uncomputed_inverted_cells"])}, indent=2))


if __name__ == "__main__":
    main()
