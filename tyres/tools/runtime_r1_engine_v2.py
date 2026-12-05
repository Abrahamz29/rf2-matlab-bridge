"""R1 engine initialization with source controls and material PatchV1 tables.

This composes the frozen runtime advance with later verified one-time source
producers. Retained fixture bytes outside the written extents remain declared
inputs; no native per-step output enters advance.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import struct

from runtime_r1_engine import (Scene, State, advance, run_straight,
                               from_capture_setup as old_setup)
from compare_r1_remaining_initial_controls import controls
from tyres.reconstruction.runtime_r1_patch_material_tables import material_tables
from tyres.reconstruction.runtime_r1_static_descriptors import (
    FlatGroundDescriptor, consumed_terrain_bytes,
    default_rgba_from_runtime_initializer, CONSUMED_FLOAT_OFFSETS,
    SURFACE_OFFSET)


def from_capture_setup(folder: Path, *, scenario=None,
                       ground: FlatGroundDescriptor = FlatGroundDescriptor()
                       ) -> tuple[Scene, State]:
    """Compose source values into retained non-produced static fixture bytes."""
    folder = Path(folder)
    scene, state = old_setup(folder, scenario=scenario)
    tgm = Path(__import__('json').loads((folder / 'before.json').read_text())
               ['target_tgm'])
    header = bytearray(state.header)
    for key, entry in controls(tgm).items():
        struct.pack_into('<d', header, int(key, 16), entry['value'])
    static = []
    used = {byte for start in (*CONSUMED_FLOAT_OFFSETS, SURFACE_OFFSET)
            for byte in range(start, start + 4)}
    for label, address, original in scene.force.static_ranges:
        if label == 'nine materials':
            if len(original) != 9 * 0x1cf8:
                raise ValueError('Nine R1 material records required')
            produced = bytearray(original)
            for material, values in enumerate(material_tables(scene.force.model,
                                                               tgm), 1):
                struct.pack_into('<1716f', produced,
                                 material * 0x1cf8 + 0x228, *values)
            value = bytes(produced)
        elif label == 'named terrain descriptor extent' and \
                address == scene.force.material_base:
            produced = bytearray(original)
            ground_bytes = consumed_terrain_bytes(ground)
            for offset in used:
                produced[offset] = ground_bytes[offset]
            value = bytes(produced)
        elif label == 'vertex RGBA':
            value = default_rgba_from_runtime_initializer()
        else:
            value = original
        static.append((label, address, value))
    force = replace(scene.force, static_ranges=tuple(static))
    return (replace(scene, force=force, initial_header=bytes(header)),
            replace(state, header=bytes(header)))
