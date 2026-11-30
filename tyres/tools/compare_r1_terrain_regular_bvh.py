"""Replay regular aac590 selection and its empty-special-grid path.

The 7x7 special-grid primitive branch is inventoried, not replayed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

from capture_r1_precontact_frame import R1_SHA
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from compare_r1_precontact_terrain import validate_combined_manifest
from tyres.reconstruction.runtime_terrain_bvh import (
    QueryBounds, select_regular_triangles,
)


def _span(meta: dict, raw: bytes, label: str) -> bytes:
    matches = [r for r in meta["ranges"] if r["label"] == label]
    if len(matches) != 1:
        raise ValueError("Missing or repeated terrain range: " + label)
    row = matches[0]
    return raw[row["offset"]:row["offset"] + row["size"]]


def _f32(value: float) -> float:
    return struct.unpack("<f", struct.pack("<f", value))[0]


def _bounds(input_meta: dict, query_raw: bytes) -> QueryBounds:
    if len(query_raw) != 64 or input_meta["resolution"] != 7:
        raise ValueError("R1 7x7 terrain query required")
    spacing = struct.unpack("<d", bytes.fromhex(input_meta["xmm3_low64"]))[0]
    if not math.isfinite(spacing) or spacing <= 0.:
        raise ValueError("Finite positive terrain spacing required")
    x = struct.unpack_from("<d", query_raw, 0)[0]
    z = struct.unpack_from("<d", query_raw, 16)[0]
    # 140aac6bd..aac6ef: convert integer 6, multiply in double, add in
    # double, then round each bound to binary32.
    extent = float(6) * spacing
    return QueryBounds(_f32(x), _f32(z), _f32(x + extent), _f32(z + extent))


def compare(capture: Path) -> dict:
    capture = Path(capture)
    manifest, observed = validate_combined_manifest(capture)
    before = json.loads((capture / "before.json").read_text(encoding="utf-8"))
    if (manifest.get("source_sha256") != EXPECTED_SOURCE or
            before.get("source_sha256") != EXPECTED_SOURCE or
            manifest.get("tgm_sha256") != R1_SHA or
            before.get("tgm_sha256") != R1_SHA):
        raise ValueError("R1 executable/TGM identity changed")
    input_meta = json.loads((capture / "terrain_input-ranges.json").read_text(encoding="utf-8"))
    output_meta = json.loads((capture / "terrain_output-ranges.json").read_text(encoding="utf-8"))
    input_raw = (capture / "terrain_input.bin").read_bytes()
    output_raw = (capture / "terrain_output.bin").read_bytes()
    if (hashlib.sha256(input_raw).hexdigest() !=
            observed["terrain"]["raw_sha256"]["terrain_input"] or
            hashlib.sha256(output_raw).hexdigest() !=
            observed["terrain"]["raw_sha256"]["terrain_output"]):
        raise ValueError("Terrain raw packet identity changed")
    query = _bounds(input_meta, _span(input_meta, input_raw, "query"))
    nodes = _span(input_meta, input_raw, "terrain BVH nodes")
    primitives = _span(input_meta, input_raw, "terrain primitives")
    vertices = _span(input_meta, input_raw, "terrain vertices")
    selection = select_regular_triangles(nodes, primitives, vertices, query)
    base = int(input_meta["primitiveBase"], 16)
    native_ptrs = tuple(int(p, 16) for p in output_meta["primitives"])
    native_indices = []
    for i, ptr in enumerate(native_ptrs):
        offset = ptr - base
        if offset < 0 or offset % 24 or offset + 24 > len(primitives):
            raise ValueError("Native triangle pointer outside captured primitive array")
        index = offset // 24
        native_indices.append(index)
        expected_indices = primitives[offset:offset + 12]
        actual_indices = _span(output_meta, output_raw, f"triangle indices {i}")
        if expected_indices != actual_indices:
            raise ValueError("Native triangle indices differ from input primitive")
        for j, vertex_index in enumerate(struct.unpack("<3I", expected_indices)):
            expected_vertex = vertices[vertex_index*64 + 24:vertex_index*64 + 48]
            actual_vertex = _span(output_meta, output_raw, f"triangle vertex {i}.{j}")
            if expected_vertex != actual_vertex:
                raise ValueError("Native triangle vertex differs from input allocation")
    native_indices = tuple(native_indices)
    source_indices = selection.regular_primitive_indices
    first = next((dict(ordinal=i, source=source_indices[i] if i < len(source_indices) else None,
                       native=native_indices[i] if i < len(native_indices) else None)
                  for i in range(max(len(source_indices), len(native_indices)))
                  if i >= min(len(source_indices), len(native_indices)) or
                  source_indices[i] != native_indices[i]), None)
    grid_before = (_span(input_meta, input_raw, "sample pointer grid") +
                   _span(input_meta, input_raw, "sample position grid"))
    grid_after = (capture / "terrain_grid_output.bin").read_bytes()
    if not selection.grid_primitive_visits and grid_before[:392] == bytes(392):
        # With no special primitive visited, aac590 does not write any of
        # these 49 pointer/XYZ slots. Compare the entire native packet,
        # including binary64 coordinate bits, rather than only decoded Y.
        grid_difference = next((i for i, (a, b) in enumerate(zip(grid_before, grid_after))
                                if a != b), None)
        grid_status = "exact" if grid_difference is None and len(grid_after) == 1568 else "divergent"
    else:
        grid_difference = None
        grid_status = "special_visits_not_replayed" if selection.grid_primitive_visits else "nonnull_pre_grid_not_replayed"
    return {
        "status": "divergent" if first is not None or grid_status == "divergent" else
                  "exact" if grid_status == "exact" else "partial",
        "identity": {"source_sha256": EXPECTED_SOURCE, "tgm_sha256": R1_SHA,
                     "input_sha256": observed["terrain"]["raw_sha256"]["terrain_input"],
                     "output_sha256": observed["terrain"]["raw_sha256"]["terrain_output"],
                     "thread": observed["terrain"]["thread"],
                     "frame": observed["terrain"]["frame"]},
        "query_bounds_binary32": vars(query),
        "regular": {"source_primitive_indices": source_indices,
                    "native_primitive_indices": native_indices,
                    "source_count": len(source_indices), "native_count": len(native_indices),
                    "first_difference": first},
        "grid": {"status": grid_status,
                 "visited_primitive_indices": selection.grid_primitive_visits,
                 "first_differing_byte": grid_difference,
                 "source_no_special_grid_sha256": hashlib.sha256(grid_before).hexdigest()
                     if grid_status in ("exact", "divergent") else None,
                 "native_grid_output_sha256": observed["grid_output_sha256"]},
        "visited_bvh_nodes": selection.visited_nodes,
        "scope": "Regular aac590 triangle-pointer vector and 49 grid slots only when no special primitive is visited and the pre-grid is null, from same-call captured terrain input",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.capture)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("status", "regular", "grid")}, indent=2))


if __name__ == "__main__":
    main()
