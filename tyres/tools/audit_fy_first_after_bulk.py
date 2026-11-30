"""Replay only the downstream force phases of a captured native Fy step.

The native post-bulk vector is the input. This isolates links, pressure,
anchors and the plane from bulk preparation and accumulation.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

from compare_native_fy_trajectory import read_phase, vector_difference
from capture_rf2_fy_bulk_seed import validate_directory
from tyres.reconstruction.qsa_links import accumulate_link
from tyres.reconstruction.qsa_pressure import pressure_quad, anchor_force, plane_penalty


def audit(folder: Path) -> dict:
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    if manifest["source_sha256"] != before["source_sha256"] or manifest["tgm_sha256"] != before["tgm_sha256"]:
        raise ValueError("Capture identities differ")
    if json.loads(json.dumps(validate_directory(folder, before))) != manifest["observation"]:
        raise ValueError("Captured phase validation differs from manifest")
    entry, header, entry_rows, _, ranges = read_phase(folder, "entry")
    post, post_header, post_rows, _, _ = read_phase(folder, "post_bulk")
    final, final_header, final_rows, _, _ = read_phase(folder, "final")
    count, layers, sections = before["nodes"], before["layers"], before["sections"]
    if (count, layers, sections, len(post_rows)) != (69, 2, 210, 28980):
        raise ValueError("Unexpected R1 QSA dimensions")
    if any(row[3:10] != post_rows[i][3:10] or row[3:10] != final_rows[i][3:10]
           for i, row in enumerate(entry_rows)):
        raise ValueError("Dynamic state changed during force assembly")
    if header != post_header or header != final_header:
        raise ValueError("QSA controls changed during force assembly")
    p = tuple(row[6:9] for row in post_rows)
    v = tuple(row[3:6] for row in post_rows)
    forces = [tuple(row[:3]) for row in post_rows]
    profile = ranges["profile"]
    if len(profile) != count * 0x2d0:
        raise ValueError("Profile dimensions differ")
    def idx(section, layer, node):
        return (((section % sections) * layers + layer) * count + node)
    tension, compression, blend = (struct.unpack_from("<d", header, o)[0] for o in (0x130, 0x138, 0x140))
    for section in range(sections):
        for node in range(count):
            a = idx(section, 0, node)
            for slot, (ds, dn) in enumerate(((1, 0), (1, 1), (0, 1), (-1, 1))):
                if node + dn >= count:
                    continue
                b = idx(section + ds, 0, node + dn)
                offset = node * 0x2d0 + 0xf8 + slot * 0x38
                rest, kt, kc = struct.unpack_from("<3d", profile, offset)
                forces[a], forces[b] = accumulate_link(
                    p[a], p[b], v[a], v[b], forces[a], forces[b],
                    rest_length=rest, tension_stiffness=kt, compression_stiffness=kc,
                    damping=struct.unpack_from("<d", profile, offset + 0x20)[0],
                    bypass_transition=bool(profile[offset + 0x18]),
                    tension_fraction=tension, compression_fraction=compression, blend=blend)
    inner_pressure = struct.unpack_from("<d", header, 0x48)[0]
    outer_pressure = struct.unpack_from("<d", header, 0x38)[0]
    for section in range(sections):
        for layer in (0, layers - 1):
            pressure = -inner_pressure if layer == 0 else outer_pressure
            for node in range(count - 1):
                quad = (idx(section, layer, node), idx(section + 1, layer, node),
                        idx(section + 1, layer, node + 1), idx(section, layer, node + 1))
                result = pressure_quad(*(p[i] for i in quad), pressure, [forces[i] for i in quad])
                for i, value in zip(quad, result):
                    forces[i] = value
    after_pressure = tuple(forces)
    for section in range(sections):
        for node in range(count):
            offset = node * 0x2d0
            stiffness = struct.unpack_from("<d", profile, offset + 0xc8)[0]
            if stiffness == 0:
                continue
            inner = tuple(before["profile"][node]["inner"])
            outer = struct.unpack_from("<2d", profile, offset)
            for layer in range(layers):
                i = idx(section, layer, node)
                forces[i] = anchor_force(
                    p[i], inner, outer, layer_index=layer, layer_count=layers,
                    section_index=section, section_count=sections, stiffness=stiffness,
                    initial_force=forces[i])
    after_anchors = tuple(forces)
    normal = tuple(struct.unpack_from("<d", header, o)[0] for o in (0x70, 0x78, 0x80))
    offset = struct.unpack_from("<d", header, 0x88)[0]
    plane_applications = 0
    for section in range(sections):
        for node in range(count):
            i = idx(section, layers - 1, node)
            stiffness = struct.unpack_from("<d", profile, node * 0x2d0 + 0x2c8)[0]
            forces[i], magnitude = plane_penalty(p[i], normal, offset, stiffness, forces[i])
            plane_applications += magnitude != 0
    native_final = tuple(row[:3] for row in final_rows)
    diff = vector_difference(forces, native_final)
    anchor_nodes = [idx(section, layer, node) for section in range(sections)
                    for layer in range(layers) for node in (0, 68)]
    anchor_set = set(anchor_nodes)
    anchor_component_errors = [abs(forces[i][axis] - native_final[i][axis])
                               for i in anchor_nodes for axis in range(3)]
    other_component_errors = [abs(force[axis] - native_final[i][axis])
                              for i, force in enumerate(forces) if i not in anchor_set
                              for axis in range(3)]
    return {
        "source_sha256": manifest["source_sha256"], "tgm_sha256": manifest["tgm_sha256"],
        "stage_raw_sha256": {x: y["sha256"] for x, y in (("entry", entry), ("post_bulk", post), ("final", final))},
        "plane_nonzero": plane_applications,
        "native_post_bulk_max_force_n": max(math.hypot(*row[:3]) for row in post_rows),
        "same_entry_after_bulk_final_error": diff,
        "anchor_exact_components": sum(error == 0 for error in anchor_component_errors),
        "anchor_components": len(anchor_component_errors),
        "nonanchor_exact_components": sum(error == 0 for error in other_component_errors),
        "nonanchor_components": len(other_component_errors),
        "differing_anchor_sector_axis": [
            {"section": section, "layer": layer, "profile": node, "axis": axis,
             "offline_minus_native_n": forces[i][axis] - native_final[i][axis]}
            for section in range(sections) for layer in range(layers) for node in (0, 68)
            for i in (idx(section, layer, node),) for axis in range(3)
            if forces[i][axis] != native_final[i][axis]
        ],
        "anchor_max_component_error_n": max(anchor_component_errors),
        "nonanchor_max_component_error_n": max(other_component_errors),
        "anchor_input_state_count": len(after_anchors),
        "pressure_input_state_count": len(after_pressure),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.capture), indent=2))
