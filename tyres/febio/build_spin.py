"""Export an M3 steady rotation check for an inflated or frictionlessly loaded tyre."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from build_static import MESH_PROFILES, add_curve, build_deck, element, fixed_beads, step_with_road


def build_spin_deck(config, mesh_profile, angular_speed, footprint, *, mesh_override=None):
    if not math.isfinite(angular_speed):
        raise ValueError("Angular speed must be finite")
    root, manifest = build_deck(config, mesh_profile, mesh_override=mesh_override)
    for domain in root.findall("MeshDomains/SolidDomain"):
        if domain.get("type") == "three-field-solid":
            domain.set("type", "tyre-ale-three-field")

    steps = root.find("Step")
    if footprint:
        travel = config["operating_point"]["plate_travel_m"]
        end_time = manifest["footprint_time"]
    else:
        steps.remove(steps[-1])
        travel = 0.0
        end_time = manifest["inflation_time"]
        manifest.pop("footprint_time")
        manifest["road_final_z_m"] = manifest["road_initial_z_m"]

    spin = step_with_road(steps, end_time + 1, "Steady rotation", travel, 8)
    if config["reference_geometry"] == "as_built_zero_pressure":
        fixed_beads(element(spin, "Boundary"))
    solver = spin.find("Control/solver")
    solver.set("type", "tyre-steady-rolling")
    controllers = root.find("LoadData")
    ident = max(int(curve.get("id")) for curve in controllers) + 1
    add_curve(controllers, ident, [(0, 0), (end_time, 0), (end_time + 1, 1)])
    element(solver, "angular_speed", angular_speed, lc=ident)
    manifest.update(
        spin_time=end_time + 1,
        angular_speed_rad_s=angular_speed,
        spin_contact="frictionless" if footprint else "clearance",
    )
    ET.indent(root)
    return root, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mesh-profile", choices=MESH_PROFILES, default="tiny")
    parser.add_argument("--angular-speed", type=float, required=True, help="Signed speed, rad/s about +X")
    parser.add_argument("--footprint", action="store_true", help="Hold the plate at the end of the static load step")
    args = parser.parse_args()
    content = args.model.read_bytes()
    deck, manifest = build_spin_deck(json.loads(content), args.mesh_profile, args.angular_speed, args.footprint)
    manifest["model_input_sha256"] = sha256(content).hexdigest()
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "model.feb").open("xb") as stream:
        ET.ElementTree(deck).write(stream, encoding="utf-8", xml_declaration=True)
    with (args.out / "mesh.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
