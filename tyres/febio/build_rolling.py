"""Export an M4 steady rolling experiment with prescribed rotation and road speed."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from build_spin import build_spin_deck
from build_static import MESH_PROFILES, element, prescribed_zero, value_in_range


TABLE_AXES = {"pressure_pa": 0.0, "speed_m_s": 0.0, "temperature_k": 0.0}


def load_friction_table(path):
    table = json.loads(path.read_bytes())
    shape = []
    for key, minimum in TABLE_AXES.items():
        axis = table[key]
        if not isinstance(axis, list) or not axis:
            raise ValueError(f"{key} must be a nonempty array")
        for value in axis:
            value_in_range(value, key, minimum, inclusive=key != "temperature_k")
        if any(a >= b for a, b in zip(axis, axis[1:])):
            raise ValueError(f"{key} must be strictly increasing")
        shape.append(len(axis))
    coefficients = table["coefficients"]
    if not isinstance(coefficients, list) or len(coefficients) != math.prod(shape):
        raise ValueError("Coefficient count must equal the size of the pressure-speed-temperature grid")
    for value in coefficients:
        value_in_range(value, "coefficient", 0, inclusive=True)
    return table


def add_friction_arguments(parser):
    law = parser.add_mutually_exclusive_group()
    law.add_argument("--mu", type=float)
    law.add_argument("--friction-table", type=Path, help="Friction coefficient table in JSON")


def build_rolling_deck(config, mesh_profile, angular_speed, road_x, road_y, mu, shear_stiffness,
                       friction_table=None):
    if not math.isfinite(angular_speed) or angular_speed == 0:
        raise ValueError("The rolling contact requires a nonzero finite angular speed")
    if not all(map(math.isfinite, (road_x, road_y))):
        raise ValueError("Road velocities must be finite")
    mu = 0.9 if mu is None else mu
    value_in_range(mu, "Coulomb coefficient", 0, inclusive=True)
    value_in_range(shear_stiffness, "tangential penalty stiffness", 0)
    root, manifest = build_spin_deck(config, mesh_profile, angular_speed, footprint=True)
    contact = root.find("Contact/contact")
    contact.set("type", "tyre-ale-plane")
    for parameter in list(contact):
        if parameter.tag != "penalty":
            contact.remove(parameter)
    solver = root.find("Step/step[last()]/Control/solver")
    ramp = solver.find("angular_speed").get("lc")
    element(contact, "tangential_penalty", shear_stiffness)
    element(contact, "temperature_k", config["operating_point"]["temperature_k"])
    if friction_table is None:
        element(contact, "fric_coeff", mu, lc=ramp)
        friction = {"model": "coulomb", "mu": mu}
    else:
        for key in (*TABLE_AXES, "coefficients"):
            element(contact, "friction_" + key, friction_table[key])
        friction = {"model": "tabulated_coulomb", "table": friction_table}
    element(contact, "road_x", road_x, lc=ramp)
    element(contact, "road_y", road_y, lc=ramp)
    # Prescribed zero displacements expose FEBio's reactions in all directions.
    for boundary in (*root.findall("Boundary"), *root.findall("Step/step/Boundary")):
        for condition in boundary.findall("bc"):
            if condition.get("node_set") == "Beads" and condition.get("type") == "zero displacement":
                boundary.remove(condition)
                for axis in "xy":
                    prescribed_zero(boundary, "Beads", axis)
    # The analytical plane has no assembled road reactions.
    logger = root.find("Output/logfile")
    for tag in ("rigid_body_data", "surface_data"):
        logger.remove(logger.find(tag))
    for var in root.findall("Output/plotfile/var"):
        if var.get("type") == "contact pressure":
            root.find("Output/plotfile").remove(var)
    manifest.update(
        spin_contact="rolling",
        rolling_contact=dict(friction, tangential_penalty_pa_per_m=shear_stiffness,
                             road_velocity_m_s=[road_x, road_y]),
    )
    ET.indent(root)
    return root, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mesh-profile", choices=MESH_PROFILES, default="tiny")
    parser.add_argument("--angular-speed", type=float, required=True, help="Signed speed, rad/s about +X")
    parser.add_argument("--road-x", type=float, default=0.0, help="Axial road velocity in m/s")
    parser.add_argument("--road-y", type=float, required=True, help="Longitudinal road velocity in m/s")
    add_friction_arguments(parser)
    parser.add_argument("--tangential-penalty", type=float, default=5e8, help="Tangential penalty in Pa/m")
    args = parser.parse_args()
    content = args.model.read_bytes()
    table = load_friction_table(args.friction_table) if args.friction_table else None
    deck, manifest = build_rolling_deck(
        json.loads(content), args.mesh_profile, args.angular_speed, args.road_x, args.road_y,
        args.mu, args.tangential_penalty, table,
    )
    manifest["model_input_sha256"] = sha256(content).hexdigest()
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "model.feb").open("xb") as stream:
        ET.ElementTree(deck).write(stream, encoding="utf-8", xml_declaration=True)
    with (args.out / "mesh.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
