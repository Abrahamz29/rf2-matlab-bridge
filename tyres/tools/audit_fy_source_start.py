"""Compare host-math and native-CRT R1 TGM initialization with virgin Fy."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction import qsa_source_init, qsa_initialization
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_native_crt_trig import sin_cos
from tyres.reconstruction.qsa_observers import total_center
from compare_native_fy_trajectory import read_phase, validate_capture, vector_difference


def audit(folder: Path, tgm: Path) -> dict:
    folder, tgm = Path(folder), Path(tgm)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    validate_capture(folder, before)
    model = load_tgm(tgm).require_valid()
    if model.sha256 != manifest["tgm_sha256"] or before["source_sha256"] != manifest["source_sha256"]:
        raise ValueError("Source/packet identity mismatch")
    _, header, rows, _, ranges = read_phase(folder, "start")
    temperature = struct.unpack_from("<d", header, 0x60)[0]
    old_mesh_pair, old_source_pair = qsa_initialization.section_sin_cos, qsa_source_init.section_sin_cos
    try:
        qsa_initialization.section_sin_cos = qsa_source_init.section_sin_cos = (
            lambda angle: (math.sin(angle), math.cos(angle)))
        source = initialize_source(model, temperature=temperature)
    finally:
        qsa_initialization.section_sin_cos, qsa_source_init.section_sin_cos = old_mesh_pair, old_source_pair
    if len(rows) != len(source["positions"]) or len(rows) != len(source["masses"]):
        raise ValueError("Different state dimensions")
    positions = vector_difference(source["positions"], tuple(row[6:9] for row in rows))
    geometry = geometry_from_tgm(model)
    corrected_positions = []
    for section in range(source["sections"]):
        angle = (section * math.tau) / source["sections"]
        sine, cosine = sin_cos(angle)
        for layer in range(source["layers"]):
            fraction = layer / (source["layers"] - 1)
            for node in geometry:
                inner, outer = node.inner, node.outer
                radial = (outer[1] - inner[1]) * fraction + inner[1]
                corrected_positions.append(((outer[0] - inner[0]) * fraction + inner[0],
                                            radial * cosine, radial * sine))
    crt_positions = vector_difference(corrected_positions, tuple(row[6:9] for row in rows))
    source_crt = initialize_source(model, temperature=temperature)
    crt_masses = [a - row[9] for a, row in zip(source_crt["masses"], rows)]
    crt_mass_worst = max(range(len(crt_masses)), key=lambda i: abs(crt_masses[i]))
    link_differences = {key: [] for key in
                        ("rest", "tension", "compression", "damping", "reference_sum", "current_sum")}
    native_profile = ranges["profile"]
    if len(native_profile) != len(source_crt["profiles"]) * 0x2d0:
        raise ValueError("Native prepared profile size changed")
    for (profile, direction), link in source_crt["links"].items():
        offset = profile * 0x2d0 + 0xf8 + direction * 0x38
        native_rest, native_tension, native_compression = struct.unpack_from("<3d", native_profile, offset)
        native_damping, native_reference, native_current = (
            struct.unpack_from("<d", native_profile, o)[0]
            for o in (offset + 0x20, offset + 0x28, offset + 0x30))
        slot = source_crt["profiles"][profile].slots[direction]
        for key, actual, expected in (
            ("rest", link.rest_length_a, native_rest),
            ("tension", link.tension_stiffness, native_tension),
            ("compression", link.compression_stiffness, native_compression),
            ("damping", link.damping, native_damping),
            ("reference_sum", slot.reference_volume_sum, native_reference),
            ("current_sum", slot.current_volume_sum, native_current),
        ):
            link_differences[key].append((actual - expected, profile, direction))
    links_summary = {}
    for key, values in link_differences.items():
        worst = max(values, key=lambda item: abs(item[0]))
        links_summary[key] = {"exact": sum(delta == 0 for delta, _, _ in values),
                              "total": len(values), "max_abs": abs(worst[0]),
                              "worst_profile_direction": worst[1:]}
    bad_sections = sorted({i // (source["layers"] * len(geometry)) for i, (a, b) in
                           enumerate(zip(source["positions"], (row[6:9] for row in rows)))
                           if a != b})
    masses = [a - row[9] for a, row in zip(source["masses"], rows)]
    mass_worst = max(range(len(masses)), key=lambda i: abs(masses[i]))
    mass_abs = max(abs(value) for value in masses)
    mass_rms = math.sqrt(sum(value * value for value in masses) / len(masses))
    source_total = sum(source["masses"])
    source_crt_observer_total = total_center(source_crt["positions"], source_crt["masses"]).total_weight
    native_total = before["total_mass"]
    return {
        "source_sha256": model.sha256,
        "native_source_sha256": manifest["source_sha256"],
        "native_start_sha256": json.loads((folder / "start-ranges.json").read_text(encoding="utf-8"))["sha256"],
        "temperature_k": temperature,
        "nodes": len(rows),
        "positions_m": positions,
        "positions_with_reconstructed_crt_m": crt_positions,
        "masses_with_reconstructed_crt_kg": {
            "exact_components": sum(value == 0.0 for value in crt_masses),
            "components": len(crt_masses),
            "max_abs": max(abs(value) for value in crt_masses),
            "worst_node": crt_mass_worst,
        },
        "source_links_with_reconstructed_crt": links_summary,
        "host_math_position_mismatch_sections": bad_sections,
        "mass_kg": {"exact_components": sum(value == 0.0 for value in masses),
                    "components": len(masses), "max_abs": mass_abs,
                    "rms": mass_rms, "worst_node": mass_worst,
                    "worst_sector_layer_profile": (mass_worst // 138, (mass_worst % 138) // 69, mass_worst % 69)},
        "mass_total_kg": {"source_sequential": source_total,
                          "source_crt_sequential": sum(source_crt["masses"]),
                          "source_crt_observer": source_crt_observer_total,
                          "native_declared": native_total,
                          "sequential_difference": source_total - native_total,
                          "observer_difference": source_crt_observer_total - native_total},
        "limitations": ["Native packet starts Fy after earlier cases; source initializer reruns TGM construction at same temperature.",
                        "This checks positions and masses, not source-only Fy force convergence or runtime contact."],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output required")
    report = audit(args.capture, args.tgm)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
