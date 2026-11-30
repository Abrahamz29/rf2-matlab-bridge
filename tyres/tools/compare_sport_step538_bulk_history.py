"""Replay native step-538 bulk from same-call prepared cells and node state.

The native cells supply historical rotations and all prepared reference fields.
This compares the force kernel and dispatch boundary, not source preparation or
the previous 537 integration steps.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_patch_bulk_history import (
    CELL_COUNT, CELL_SIZE, CHUNK_CELLS, COLOR_COUNTS, EXPECTED,
    STATE_BYTES, validate_packets,
)
from capture_rf2_qsa_matrix import digest, save_json
from compare_sport_patch_first_force import _difference, _vectors
from tyres.reconstruction.qsa_bulk import TetraRecord, hex_force_step
from tyres.reconstruction.qsa_initialization import bulk_cells
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.qsa_preparation import source_bulk_groups
from tyres.reconstruction.tgm_input import load_tgm


def _cell(raw: bytes, state_base: int, expected_nodes: tuple[int, ...]):
    if len(raw) != CELL_SIZE:
        raise ValueError("Native cell record length")
    pointers = struct.unpack_from("<8Q", raw)
    actual_nodes = []
    for address in pointers:
        delta = address - state_base
        if delta < 0 or delta >= STATE_BYTES or delta % 0xb0:
            raise ValueError("Native cell node pointer outside state vector")
        actual_nodes.append(delta // 0xb0)
    if tuple(actual_nodes) != expected_nodes:
        raise ValueError("Native cell node topology differs from source")
    reference = struct.unpack_from("<24d", raw, 0x40)
    reference = tuple(tuple(reference[i*3:i*3+3]) for i in range(8))
    thermal = struct.unpack_from("<d", raw, 0x100)[0]
    records = []
    for t in range(10):
        offset = 0x108 + t*0x118
        rotation = struct.unpack_from("<9d", raw, offset)
        gradients = struct.unpack_from("<12d", raw, offset+0x48)
        gradients = tuple(tuple(gradients[i*3:i*3+3]) for i in range(4))
        lam, mu = struct.unpack_from("<2d", raw, offset+0xa8)
        mapping = struct.unpack_from("<12d", raw, offset+0xb8)
        mapping = tuple(tuple(mapping[i*3:i*3+3]) for i in range(4))
        records.append(TetraRecord(rotation, gradients, lam, mu, mapping))
    return tuple(actual_nodes), reference, thermal, tuple(records)


class _Stats:
    def __init__(self):
        self.count = self.exact = 0
        self.max_abs = 0.0
        self.first = None

    def add(self, label, actual, expected):
        self.count += 1
        if struct.pack("<d", actual) == struct.pack("<d", expected):
            self.exact += 1
        else:
            if self.first is None:
                self.first = {"location": label, "native": actual, "source": expected}
            self.max_abs = max(self.max_abs, abs(actual-expected))

    def report(self):
        return {"exact": self.exact, "count": self.count,
                "max_abs": self.max_abs, "first_nonexact": self.first}


def compare(folder: Path, tgm: Path | None = None) -> dict:
    folder = Path(folder)
    before = json.loads((folder/"before.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    saved = json.loads((folder/"observation.json").read_text(encoding="utf-8"))
    observed = validate_packets(folder, before)
    if (observed != saved or manifest["step"] != 538 or
            manifest["source_sha256"] != before["source_sha256"] or
            manifest["tgm_sha256"] != before["tgm_sha256"] or
            manifest["packet_sha256"] != {p["name"]: p["sha256"] for p in observed["packets"]}):
        raise ValueError("Bulk manifest/observation identity")
    pre = (folder/"pre.bin").read_bytes()[0x2a0:]
    post = (folder/"post.bin").read_bytes()[0x2a0:]
    if (_vectors(pre, 0x30) != _vectors(post, 0x30) or
            _vectors(pre, 0x18) != _vectors(post, 0x18)):
        raise ValueError("Native bulk moved positions/velocities")
    positions = _vectors(pre, 0x30)
    forces = list(_vectors(pre, 0))
    source_forces = list(forces) if tgm is not None else None
    native = _vectors(post, 0)
    state_base = int(observed["state_begin"], 16)
    cell_base = int(observed["cells_begin"], 16)
    expected_nodes = tuple(bulk_cells(profile_count=49, section_count=122, layer_count=2))
    if len(expected_nodes) != CELL_COUNT:
        raise ValueError("Source topology count")
    source_cells = None
    stats = None
    if tgm is not None:
        tgm = Path(tgm)
        if digest(tgm.read_bytes()) != manifest["tgm_sha256"]:
            raise ValueError("Source preparation TGM identity")
        model = load_tgm(tgm).require_valid()
        temperature = struct.unpack_from("<d", (folder/"pre.bin").read_bytes(), 0x60)[0]
        reference = initialize_source(model, temperature=temperature)
        source_groups, _ = source_bulk_groups(
            model, reference["positions"], temperature=temperature,
            sections=122, layers=2)
        source_cells = {tuple(c.nodes): c for group in source_groups for c in group}
        if len(source_cells) != CELL_COUNT:
            raise ValueError("Source prepared cell count")
        stats = {name: _Stats() for name in (
            "reference_position", "thermal_scale", "rotation", "gradients",
            "lambda_scaled", "mu_scaled", "geometry_map")}
    chunks = tuple((folder/f"cells-{i:02d}.bin").read_bytes()
                   for i in range((CELL_COUNT+CHUNK_CELLS-1)//CHUNK_CELLS))
    def native_cell(index):
        chunk, offset = divmod(index, CHUNK_CELLS)
        start = offset*CELL_SIZE
        return chunks[chunk][start:start+CELL_SIZE]
    pointers = struct.unpack(f"<{CELL_COUNT}Q", (folder/"groups.bin").read_bytes())
    begin = 0
    for color, count in enumerate(COLOR_COUNTS):
        for address in pointers[begin:begin+count]:
            delta = address-cell_base
            if delta < 0 or delta % CELL_SIZE or delta >= CELL_COUNT*CELL_SIZE:
                raise ValueError("Native group cell pointer")
            index = delta//CELL_SIZE
            section, profile = divmod(index, 48)
            if (profile&1)+4*(section&1) != color:
                raise ValueError("Native group cell color differs from source")
            nodes, reference, thermal, records = _cell(
                native_cell(index), state_base, expected_nodes[index])
            updated = hex_force_step(
                [positions[i] for i in nodes], reference, thermal, records,
                [forces[i] for i in nodes])
            for i, force in zip(nodes, updated):
                forces[i] = force
            if source_cells is not None:
                source = source_cells[nodes]
                def visit(name, a, b):
                    for component, (x, y) in enumerate(zip(a, b)):
                        stats[name].add(f"cell={index},component={component}", x, y)
                visit("reference_position", [v for row in reference for v in row],
                      [v for row in source.reference_positions for v in row])
                visit("thermal_scale", [thermal], [source.thermal_scale])
                mixed = []
                for t, (native_record, source_record) in enumerate(zip(records, source.tetra_records)):
                    visit("rotation", native_record.rotation, source_record.rotation)
                    visit("gradients", [v for row in native_record.gradients for v in row],
                          [v for row in source_record.gradients for v in row])
                    visit("lambda_scaled", [native_record.lambda_scaled],
                          [source_record.lambda_scaled])
                    visit("mu_scaled", [native_record.mu_scaled], [source_record.mu_scaled])
                    visit("geometry_map", [v for row in native_record.geometry_map for v in row],
                          [v for row in source_record.geometry_map for v in row])
                    mixed.append(replace(source_record, rotation=native_record.rotation))
                source_updated = hex_force_step(
                    [positions[i] for i in nodes], source.reference_positions,
                    source.thermal_scale, tuple(mixed), [source_forces[i] for i in nodes])
                for i, force in zip(nodes, source_updated):
                    source_forces[i] = force
        begin += count
    result = {"identity": {"step": 538, "source_sha256": manifest["source_sha256"],
                          "tgm_sha256": manifest["tgm_sha256"],
                          "manifest_sha256": digest((folder/"manifest.json").read_bytes())},
            "native_cell_input": {"cells": CELL_COUNT, "tetra_records": CELL_COUNT*10,
                                  "group_counts": list(COLOR_COUNTS)},
            "post_bulk_force": _difference(tuple(forces), native),
            "scope": "Same-call native prepared cells and pre-bulk state; source bulk force arithmetic only"}
    if stats is not None:
        result["source_cell_fields"] = {name: value.report() for name, value in stats.items()}
        result["source_cells_with_native_rotations"] = _difference(tuple(source_forces), native)
        result["scope"] += "; separate source-prepared fields and native-rotation substitution"
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError("Fresh comparison output required")
    result = compare(args.folder, args.tgm)
    save_json(args.out, result)
    print(json.dumps(result["post_bulk_force"], indent=2))


if __name__ == "__main__":
    main()
