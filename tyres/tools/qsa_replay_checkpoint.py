"""Typed, hash-bound state checkpoints for the Sport225 case-5 replay.

The payload contains only little-endian integers and binary64 values. Loading
never executes serialized objects. Static masses, coefficients and cell order
are rebuilt from the TGM and checked by the caller's provenance gate.
"""
from __future__ import annotations

import ast
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
import platform
import struct
import sys

from tyres.reconstruction.qsa_automated import AdaptiveHistory

MAGIC = b"RF2QSA1\0"
NODE_COUNT = 11956
CELL_COUNT = 5856
TETRAS_PER_CELL = 10
ROTATION_WIDTH = 9
PREFIX = struct.Struct("<8sII")
SCALARS = struct.Struct("<I6dII3d")
VEC3 = struct.Struct("<3d")
ROTATION = struct.Struct("<9d")
PAYLOAD_SIZE = (PREFIX.size + SCALARS.size + 3 * NODE_COUNT * VEC3.size
                + CELL_COUNT * TETRAS_PER_CELL * ROTATION.size)
ACTIVE_QSA_ROOTS = ("qsa_source_state", "qsa_step", "qsa_automated",
                    "qsa_convergence", "native_bulk", "tgm_input")
ACTIVE_TOOLS = ("build_tyre_database.py", "compare_sport_case5_start_to512.py",
                "qsa_replay_checkpoint.py")


def _local_imports(tree: ast.AST, directory: Path) -> set[str]:
    """Find imported sibling modules, including imports inside functions."""
    found = set()

    def add(name: str) -> None:
        candidate = name.split(".", 1)[0]
        if candidate.isidentifier() and (directory / (candidate + ".py")).is_file():
            found.add(candidate)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.name
                if name.startswith("tyres.reconstruction."):
                    add(name.removeprefix("tyres.reconstruction."))
                else:
                    add(name)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 1:
                if node.module:
                    add(node.module)
                else:
                    for alias in node.names:
                        add(alias.name)
            elif node.level == 0 and node.module:
                if node.module.startswith("tyres.reconstruction."):
                    add(node.module.removeprefix("tyres.reconstruction."))
                else:
                    add(node.module)
    return found


def active_source_paths(root: Path) -> tuple[Path, ...]:
    """Conservative transitive closure of the replay's QSA Python imports."""
    root = Path(root)
    directory = root / "tyres/reconstruction"
    pending = list(ACTIVE_QSA_ROOTS)
    modules = set()
    while pending:
        module = pending.pop()
        if module in modules:
            continue
        path = directory / (module + ".py")
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        modules.add(module)
        pending.extend(_local_imports(tree, directory) - modules)
    paths = [directory / (name + ".py") for name in modules]
    paths += [root / "tyres/tools" / name for name in ACTIVE_TOOLS]
    return tuple(sorted(paths, key=lambda p: p.relative_to(root).as_posix()))


def source_digest(root: Path) -> str:
    """Fingerprint active QSA imports, TGM parser and replay implementation.

    Old checkpoints retain the former all-module digest and must be
    regenerated; the loader intentionally does not weaken the hash gate.
    """
    root = Path(root)
    h = hashlib.sha256()
    for path in active_source_paths(root):
        h.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0")
        h.update(hashlib.sha256(path.read_bytes()).digest())
    return h.hexdigest()


def runtime_identity() -> dict:
    return {"python": sys.version, "machine": platform.machine(),
            "pointer_bits": 8 * struct.calcsize("P")}


def _cells(groups):
    return tuple(cell for group in groups for cell in group)


def _finite(values, label: str) -> None:
    if not all(math.isfinite(x) for x in values):
        raise ValueError(f"Nonfinite checkpoint {label}")


def encode(state, history: AdaptiveHistory) -> bytes:
    if (len(state.positions) != NODE_COUNT or len(state.velocities) != NODE_COUNT or
            len(state.forces) != NODE_COUNT or len(_cells(state.bulk_groups)) != CELL_COUNT or
            type(state.step_counter) is not int or not 0 <= state.step_counter <= 512 or
            type(history.counter) is not int or not 0 <= history.counter <= 0xffffffff or
            type(history.stagnant_samples) is not int or
            not 0 <= history.stagnant_samples <= 0xffffffff or
            len(state.patch_force) != 2):
        raise ValueError("Sport225 checkpoint dimensions/counters")
    out = bytearray(PAYLOAD_SIZE)
    PREFIX.pack_into(out, 0, MAGIC, NODE_COUNT, CELL_COUNT)
    scalar = (state.ramp, state.damping, state.plane_offset,
              *state.patch_force, state.width_parameter,
              history.previous_mean, history.previous_previous_mean,
              history.reference_mean)
    _finite(scalar, "scalars")
    SCALARS.pack_into(out, PREFIX.size, state.step_counter, *scalar[:6],
                      history.counter, history.stagnant_samples, *scalar[6:])
    offset = PREFIX.size + SCALARS.size
    for name, vectors in (("positions", state.positions),
                          ("velocities", state.velocities), ("forces", state.forces)):
        for row in vectors:
            if len(row) != 3:
                raise ValueError(f"Checkpoint {name} vector width")
            _finite(row, name)
            VEC3.pack_into(out, offset, *row)
            offset += VEC3.size
    for cell in _cells(state.bulk_groups):
        if len(cell.tetra_records) != TETRAS_PER_CELL:
            raise ValueError("Checkpoint tetra count")
        for tetra in cell.tetra_records:
            if len(tetra.rotation) != ROTATION_WIDTH:
                raise ValueError("Checkpoint rotation width")
            _finite(tetra.rotation, "rotation")
            ROTATION.pack_into(out, offset, *tetra.rotation)
            offset += ROTATION.size
    if offset != PAYLOAD_SIZE:
        raise AssertionError("Checkpoint packing length")
    return bytes(out)


def decode(raw: bytes, template):
    if len(raw) != PAYLOAD_SIZE or PREFIX.unpack_from(raw, 0) != (MAGIC, NODE_COUNT, CELL_COUNT):
        raise ValueError("Checkpoint payload format/length")
    if (len(template.positions) != NODE_COUNT or len(template.velocities) != NODE_COUNT or
            len(template.forces) != NODE_COUNT or len(_cells(template.bulk_groups)) != CELL_COUNT):
        raise ValueError("Checkpoint source template dimensions")
    values = SCALARS.unpack_from(raw, PREFIX.size)
    step, ramp, damping, plane, patch_x, patch_y, width, counter, stagnant, prev, prevprev, reference = values
    if step > 512:
        raise ValueError("Checkpoint step bound")
    _finite((ramp, damping, plane, patch_x, patch_y, width, prev, prevprev, reference), "scalars")
    offset = PREFIX.size + SCALARS.size
    vectors = []
    for _ in range(3):
        rows = tuple(VEC3.unpack_from(raw, offset + i * VEC3.size) for i in range(NODE_COUNT))
        if any(not all(math.isfinite(x) for x in row) for row in rows):
            raise ValueError("Nonfinite checkpoint vector")
        vectors.append(rows)
        offset += NODE_COUNT * VEC3.size
    groups = []
    for group in template.bulk_groups:
        updated_group = []
        for cell in group:
            records = []
            for tetra in cell.tetra_records:
                rotation = ROTATION.unpack_from(raw, offset)
                _finite(rotation, "rotation")
                records.append(replace(tetra, rotation=rotation))
                offset += ROTATION.size
            updated_group.append(replace(cell, tetra_records=tuple(records)))
        groups.append(tuple(updated_group))
    if offset != PAYLOAD_SIZE:
        raise AssertionError("Checkpoint unpacking length")
    state = replace(template, positions=vectors[0], velocities=vectors[1], forces=vectors[2],
                    bulk_groups=tuple(groups), ramp=ramp, damping=damping,
                    plane_offset=plane, patch_force=(patch_x, patch_y),
                    width_parameter=width, step_counter=step)
    history = AdaptiveHistory(counter, prev, prevprev, reference, stagnant)
    return state, history


def save(folder: Path, state, history, *, provenance: dict, diagnostics: dict) -> dict:
    folder = Path(folder)
    if folder.exists():
        raise ValueError("Fresh checkpoint directory required")
    raw = encode(state, history)
    metadata = {"format": 1, "last_counter": state.step_counter,
                "payload_size": len(raw), "payload_sha256": hashlib.sha256(raw).hexdigest(),
                "provenance": provenance, "runtime": runtime_identity(),
                "diagnostics": diagnostics}
    folder.mkdir(parents=True)
    temp = folder / "payload.bin.tmp"
    temp.write_bytes(raw)
    temp.rename(folder / "payload.bin")
    (folder / "manifest.json").write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n",
                                           encoding="utf-8")
    return metadata


def load(folder: Path, template, *, expected_provenance: dict):
    folder = Path(folder)
    manifest_path = folder / "manifest.json"
    if manifest_path.stat().st_size > 262144:
        raise ValueError("Checkpoint manifest too large")
    metadata = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (metadata.get("format") != 1 or metadata.get("provenance") != expected_provenance or
            metadata.get("runtime") != runtime_identity() or
            metadata.get("payload_size") != PAYLOAD_SIZE or
            type(metadata.get("last_counter")) is not int or
            not 0 <= metadata["last_counter"] <= 512):
        raise ValueError("Checkpoint identity/format differs")
    path = folder / "payload.bin"
    if path.stat().st_size != PAYLOAD_SIZE:
        raise ValueError("Checkpoint payload size differs")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != metadata.get("payload_sha256"):
        raise ValueError("Checkpoint payload hash differs")
    state, history = decode(raw, template)
    if state.step_counter != metadata["last_counter"]:
        raise ValueError("Checkpoint step metadata differs")
    diag = metadata.get("diagnostics")
    if not isinstance(diag, dict) or not isinstance(diag.get("checkpoints"), list):
        raise ValueError("Checkpoint diagnostics shape")
    return state, history, diag, metadata
