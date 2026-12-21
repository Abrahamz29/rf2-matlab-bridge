"""Export an M4 steady rolling experiment with prescribed rotation and road speed."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from build_spin import build_spin_deck
from build_static import MESH_PROFILES, add_curve, element, prescribed_zero, value_in_range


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
    parser.add_argument("--contact-angular-subdivisions", type=int, default=1,
                        help="Circumferential quadrature subdivisions per tread face")
    parser.add_argument("--contact-profile-subdivisions", type=int, default=1,
                        help="Transverse quadrature subdivisions per tread face")


def add_mesh_arguments(parser):
    parser.add_argument("--sectors", type=int, help="Override the circumferential sector count")
    parser.add_argument("--near-sectors", type=int, help="Override the sector count in the refined region")
    parser.add_argument("--profile-intervals", type=int, help="Override the profile interval count before local changes")
    parser.add_argument("--refine-profile-range", dest="profile_refinement", type=float, nargs=3,
                        metavar=("START_S", "END_S", "SUBDIVISIONS"), help="Subdivide profile cells in this range")
    parser.add_argument("--coarsen-profile-outside", dest="profile_coarsening", type=float, nargs=3,
                        metavar=("START_S", "END_S", "GROUP_SIZE"),
                        help="Merge profile intervals outside this protected range at existing stations")


def mesh_overrides(arguments):
    return {
        key: value for key in ("sectors", "near_sectors", "profile_intervals", "profile_refinement", "profile_coarsening")
        if (value := getattr(arguments, key, None)) is not None
    }


def tilt_road(root, manifest, config, camber_deg):
    if not math.isfinite(camber_deg) or abs(camber_deg) >= 90:
        raise ValueError("Flat-road camber must be finite and strictly between -90 and 90 degrees")
    gamma = math.radians(camber_deg)
    sine, cosine = math.sin(gamma), math.cos(gamma)
    reference_z = manifest["road_initial_z_m"]
    travel = config["operating_point"]["plate_travel_m"]
    if camber_deg != 0:
        gap = config["operating_point"]["plate_gap_m"]
        lowest = min(sine * x + cosine * z for x, _, z in manifest["nodes"])
        top = (lowest - gap) / cosine
        for node in root.findall('Mesh/Nodes[@name="RoadNodes"]/node'):
            x, y, z = map(float, node.text.split(","))
            thickness = z - reference_z
            node.text = f"{cosine*x + sine*thickness},{y},{top - sine*x + cosine*thickness}"
        for value in root.findall('Step/step/Rigid/rigid_bc[@type="rigid_displacement"]/value'):
            value.text = str(float(value.text) / cosine)
        manifest.update(road_initial_z_m=top, road_final_z_m=top + travel / cosine)
    manifest.update(
        camber_deg=camber_deg, road_normal=[sine, 0.0, cosine],
        road_initial_normal_offset_m=cosine * manifest["road_initial_z_m"],
        road_final_normal_offset_m=cosine * manifest["road_final_z_m"],
    )


def add_velocity_curves(root, road_x, road_y, footprint_time, spin_time):
    """Keep archived parameter scales at unity so both speeds can change on restart."""
    data = root.find("LoadData")
    contact = root.find("Contact/contact")
    first = max(int(curve.get("id")) for curve in data) + 1
    for ident, (axis, speed) in enumerate((("road_x", road_x), ("road_y", road_y)), first):
        add_curve(data, ident, [(0, 0), (footprint_time, 0), (spin_time, speed)])
        element(contact, axis, 1, lc=ident)


def build_rolling_deck(config, mesh_profile, angular_speed, road_x, road_y, mu, shear_stiffness,
                       friction_table=None, camber_deg=0, *, mesh_override=None, contact_angular_subdivisions=1,
                       contact_profile_subdivisions=1, separate_velocity_curves=False):
    if not math.isfinite(angular_speed) or angular_speed == 0:
        raise ValueError("The rolling contact requires a nonzero finite angular speed")
    if not all(map(math.isfinite, (road_x, road_y))):
        raise ValueError("Road velocities must be finite")
    mu = 0.9 if mu is None else mu
    value_in_range(mu, "Coulomb coefficient", 0, inclusive=True)
    value_in_range(shear_stiffness, "tangential penalty stiffness", 0)
    rules = {"angular_subdivisions": contact_angular_subdivisions, "profile_subdivisions": contact_profile_subdivisions}
    if any(type(n) is not int or n < 1 for n in rules.values()):
        raise ValueError("Contact quadrature subdivisions must be a positive integer")
    refined_rules = {axis: n for axis, n in rules.items() if n > 1}
    root, manifest = build_spin_deck(
        config, mesh_profile, angular_speed, footprint=True, mesh_override=mesh_override,
    )
    tilt_road(root, manifest, config, camber_deg)
    contact = root.find("Contact/contact")
    contact.set("type", "tyre-ale-plane")
    for parameter in list(contact):
        if parameter.tag != "penalty":
            contact.remove(parameter)
    solver = root.find("Step/step[last()]/Control/solver")
    ramp = solver.find("angular_speed").get("lc")
    element(contact, "tangential_penalty", shear_stiffness)
    for axis, n in refined_rules.items():
        element(contact, axis, n)
    element(contact, "temperature_k", config["operating_point"]["temperature_k"])
    if friction_table is None:
        element(contact, "fric_coeff", mu, lc=ramp)
        friction = {"model": "coulomb", "mu": mu}
    else:
        for key in (*TABLE_AXES, "coefficients"):
            element(contact, "friction_" + key, friction_table[key])
        friction = {"model": "tabulated_coulomb", "table": friction_table}
    if separate_velocity_curves:
        add_velocity_curves(root, road_x, road_y, manifest["footprint_time"], manifest["spin_time"])
    else:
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
        rolling_contact=dict(friction, **refined_rules, tangential_penalty_pa_per_m=shear_stiffness,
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
    parser.add_argument("--camber-deg", type=float, default=0.0, help="Road-plane tilt about the axle-frame Y axis")
    add_mesh_arguments(parser)
    add_friction_arguments(parser)
    parser.add_argument("--tangential-penalty", type=float, default=5e8, help="Tangential penalty in Pa/m")
    args = parser.parse_args()
    content = args.model.read_bytes()
    table = load_friction_table(args.friction_table) if args.friction_table else None
    deck, manifest = build_rolling_deck(
        json.loads(content), args.mesh_profile, args.angular_speed, args.road_x, args.road_y,
        args.mu, args.tangential_penalty, table, args.camber_deg, mesh_override=mesh_overrides(args),
        contact_angular_subdivisions=args.contact_angular_subdivisions,
        contact_profile_subdivisions=args.contact_profile_subdivisions,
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
