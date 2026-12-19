"""Export an axisymmetric, layered tyre to a FEBio 4.13 static experiment."""

import argparse
from dataclasses import asdict
from hashlib import sha256
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from mesh import build_mesh


MESH_PROFILES = {
    "tiny": (12, 6, 2),
    "smoke": (24, 12, 12),
    "fast": (80, 48, 32),
    "standard": (128, 64, 48),
    "reference": (192, 96, 72),
}
RUBBER_PROPERTIES = ("c1_pa", "c2_pa", "bulk_pa", "density_kg_m3")


def element(parent, tag, value=None, **attributes):
    child = ET.SubElement(parent, tag, {key: str(val) for key, val in attributes.items()})
    if isinstance(value, (tuple, list)):
        child.text = ",".join(str(item) for item in value)
    elif value is not None:
        child.text = str(value)
    return child


def value_in_range(value, name, minimum, inclusive=False):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if value < minimum or (value == minimum and not inclusive):
        raise ValueError(f"{name} must be {'at least' if inclusive else 'greater than'} {minimum}")
    return value


def rubber_at(name, points, temperature):
    if not points:
        raise ValueError(f"rubber {name} has no material data")
    temperatures = [value_in_range(point["temperature_k"], name + " temperature", 0) for point in points]
    if any(first >= second for first, second in zip(temperatures, temperatures[1:])):
        raise ValueError(f"rubber {name} requires strictly increasing temperatures")
    for point in points:
        for key in RUBBER_PROPERTIES:
            value_in_range(point[key], name + " " + key, 0, inclusive=key.startswith(("c1", "c2")))
        if point["c1_pa"] + point["c2_pa"] == 0:
            raise ValueError(f"rubber {name} requires positive shear stiffness")
    if len(points) == 1:
        return {key: points[0][key] for key in RUBBER_PROPERTIES}
    for low, high in zip(points, points[1:]):
        if low["temperature_k"] <= temperature <= high["temperature_k"]:
            ratio = (temperature - low["temperature_k"]) / (high["temperature_k"] - low["temperature_k"])
            return {key: low[key] + ratio * (high[key] - low[key]) for key in RUBBER_PROPERTIES}
    raise ValueError(f"{temperature:g} K is outside the material data for rubber {name}")


def add_material(parent, ident, name, rubber, fibers):
    mat = element(parent, "material", id=ident, name=name,
                  type="uncoupled solid mixture" if fibers else "Mooney-Rivlin")
    element(mat, "density", rubber["density_kg_m3"])
    element(mat, "k", rubber["bulk_pa"])
    matrix = element(mat, "solid", type="Mooney-Rivlin") if fibers else mat
    for key in ("c1", "c2"):
        element(matrix, key, rubber[key + "_pa"])
    for fiber in fibers:
        angle = math.radians(fiber["angle_deg"])
        if not math.isfinite(angle):
            raise ValueError("cord angle must be finite")
        law = element(mat, "solid", type="fiber-pow-linear-uncoupled")
        element(law, "fiber", (math.cos(angle), math.sin(angle), 0.0), type="vector")
        element(law, "E", value_in_range(fiber["effective_modulus_pa"], "cord effective modulus", 0))
        element(law, "lam0", value_in_range(fiber["toe_stretch"], "cord toe stretch", 1))
        element(law, "beta", value_in_range(fiber.get("toe_exponent", 2), "cord toe exponent", 2, True))


def surface(parent, name, faces):
    part = element(parent, "Surface", name=name)
    for index, face in enumerate(faces, 1):
        element(part, "quad4", face, id=index)


def add_curve(parent, ident, points):
    curve = element(parent, "load_controller", id=ident, type="loadcurve")
    element(curve, "interpolate", "LINEAR")
    element(curve, "extend", "CONSTANT")
    entries = element(curve, "points")
    for point in points:
        element(entries, "pt", point)


def step_with_road(parent, ident, name, travel, steps):
    step = element(parent, "step", id=ident, name=name)
    control = element(step, "Control")
    element(control, "analysis", "STATIC")
    element(control, "time_steps", steps)
    element(control, "step_size", 1 / steps)
    solver = element(control, "solver")
    element(solver, "symmetric_stiffness", 0)
    element(solver, "rtol", 1e-8)
    element(solver, "min_residual", 1e-8)
    element(solver, "dtol", 1e-5)
    element(solver, "etol", 1e-5)
    element(solver, "qn_method", type="full Newton")
    stepper = element(control, "time_stepper")
    for key, val in (("dtmin", 0.0001), ("dtmax", 1 / steps), ("max_retries", 12), ("opt_iter", 8)):
        element(stepper, key, val)
    rigid = element(step, "Rigid")
    motion = element(rigid, "rigid_bc", type="rigid_displacement")
    element(motion, "rb", "Road")
    element(motion, "dof", "z")
    element(motion, "relative", 0)
    element(motion, "value", travel, **({"lc": 2} if ident == 2 else {}))


def build_deck(config, mesh_profile):
    if config["schema_version"] != 1:
        raise ValueError("only tyre schema version 1 is supported")
    if config.get("reference_geometry") != "mounted_zero_pressure":
        raise ValueError("static exporter requires the mounted, zero-pressure reference geometry")
    op = config["operating_point"]
    temperature = value_in_range(op["temperature_k"], "temperature", 0)
    pressure = value_in_range(op["gauge_pressure_pa"], "gauge pressure", 0, True)
    gap = value_in_range(op["plate_gap_m"], "plate gap", 0)
    travel = value_in_range(op["plate_travel_m"], "plate travel", 0)
    penalty = value_in_range(op.get("normal_penalty_pa_per_m", 2e9), "normal contact penalty", 0)
    sectors, near_sectors, profile_intervals = MESH_PROFILES[mesh_profile]
    mesh_config = dict(config)
    mesh_config["mesh"] = {
        "sectors": sectors, "near_sectors": near_sectors, "profile_intervals": profile_intervals,
        "near_half_angle_rad": op.get("near_half_angle_rad", 0.42),
    }
    mesh = build_mesh(mesh_config)

    root = ET.Element("febio_spec", version="4.0")
    element(root, "Module", type="solid")
    materials = element(root, "Material")
    geometry = element(root, "Mesh")
    domains = element(root, "MeshDomains")
    data = element(root, "MeshData")
    points = element(geometry, "Nodes", name="TyreNodes")
    for ident, coords in enumerate(mesh.nodes, 1):
        element(points, "node", coords, id=ident)

    groups = {}
    for cell in mesh.elements:
        groups.setdefault((cell.layer, cell.active), []).append(cell)
    regions = []
    for ident, ((layer_id, active), cells) in enumerate(groups.items(), 1):
        layer = config["layers"][layer_id]
        rubber_name = layer["rubber"] if active else layer["fill_rubber"]
        rubber = rubber_at(rubber_name, config["rubbers"][rubber_name], temperature)
        name = f"TyrePly{layer_id + 1}_{'Ply' if active else 'Fill'}"
        fibers = layer.get("fibers", []) if active else []
        add_material(materials, ident, name, rubber, fibers)
        group = element(geometry, "Elements", name=name, type="hex8")
        for cell in cells:
            element(group, "elem", cell.nodes, id=cell.id)
        element(domains, "SolidDomain", name=name, mat=name, type="three-field-solid")
        if fibers:
            axes = element(data, "ElementData", type="mat_axis", elem_set=name)
            for local_id, cell in enumerate(cells, 1):
                entry = element(axes, "elem", lid=local_id)
                element(entry, "a", cell.e_circ)
                element(entry, "d", cell.e_meridian)
        regions.append({
            "domain": name, "layer": layer["name"], "reinforced": bool(fibers),
            "rubber": rubber_name, "rubber_parameters": rubber,
            "fiber_families": fibers, "element_ids": [cell.id for cell in cells],
        })

    plate_id = len(groups) + 1
    plate_material = element(materials, "material", id=plate_id, name="Road", type="rigid body")
    element(plate_material, "density", 7800)
    radius = max(point["outer_m"][1] for point in config["profile"])
    extent = 2 * max(radius, max(abs(node[0]) for node in mesh.nodes))
    road_z = -radius - gap
    plate_nodes = tuple(range(len(mesh.nodes) + 1, len(mesh.nodes) + 9))
    road_nodes = element(geometry, "Nodes", name="RoadNodes")
    corners = ((-extent, -extent), (extent, -extent), (extent, extent), (-extent, extent))
    coords = [(x, y, z) for z in (road_z - 0.01, road_z) for x, y in corners]
    for ident, position in zip(plate_nodes, coords, strict=True):
        element(road_nodes, "node", position, id=ident)
    road_elements = element(geometry, "Elements", name="RoadDomain", type="hex8")
    element(road_elements, "elem", plate_nodes, id=len(mesh.elements) + 1)
    element(domains, "SolidDomain", name="RoadDomain", mat="Road")

    beads = (*mesh.bead_start, *mesh.bead_end)
    element(geometry, "NodeSet", beads, name="Beads")
    element(geometry, "NodeSet", list(range(1, len(mesh.nodes) + 1)), name="Tyre")
    surface(geometry, "Cavity", mesh.inside)
    surface(geometry, "TyreOutside", mesh.exterior)
    surface(geometry, "RoadTop", (plate_nodes[4:],))
    pair = element(geometry, "SurfacePair", name="TyreRoad")
    element(pair, "primary", "TyreOutside")
    element(pair, "secondary", "RoadTop")
    boundary = element(root, "Boundary")
    fixed = element(boundary, "bc", type="zero displacement", node_set="Beads")
    for direction in "xy":
        element(fixed, direction + "_dof", 1)
    prescribed = element(boundary, "bc", type="prescribed displacement", node_set="Beads")
    element(prescribed, "dof", "z")
    element(prescribed, "value", 0)
    rigid = element(root, "Rigid")
    fixed_road = element(rigid, "rigid_bc", type="rigid_fixed")
    element(fixed_road, "rb", "Road")
    for direction in "xyuvw":
        element(fixed_road, f"R{direction}_dof", 1)

    load = element(element(root, "Loads"), "surface_load", type="pressure", surface="Cavity")
    element(load, "pressure", pressure, lc=1)
    element(load, "symmetric_stiffness", 0)
    contact = element(element(root, "Contact"), "contact", type="sliding-elastic", surface_pair="TyreRoad")
    for key, val in (("laugon", 0), ("auto_penalty", 0), ("penalty", penalty),
                     ("fric_coeff", 0), ("symmetric_stiffness", 0), ("search_radius", gap + travel)):
        element(contact, key, val)
    controllers = element(root, "LoadData")
    add_curve(controllers, 1, ((0, 0), (1, 1), (2, 1)))
    add_curve(controllers, 2, ((0, 0), (1, 0), (2, 1)))
    steps = element(root, "Step")
    step_with_road(steps, 1, "Inflation", 0, 8)
    step_with_road(steps, 2, "Footprint", travel, 12)

    output = element(root, "Output")
    log = element(output, "logfile")
    element(log, "node_data", data="x;y;z;Rx;Ry;Rz", node_set="Tyre", file="nodes.csv", delim=",")
    element(log, "rigid_body_data", plate_id, data="Fx;Fy;Fz", file="forces.csv", delim=",")
    element(log, "surface_data", data="contact area", surface="TyreOutside", file="contact.csv", delim=",")
    plot = element(output, "plotfile", type="febio")
    for variable in ("displacement", "stress", "contact pressure"):
        element(plot, "var", type=variable)
    manifest = asdict(mesh)
    manifest.update(
        name=config["name"], schema_version=1, reference_geometry=config["reference_geometry"],
        mesh_profile=mesh_profile, operating_point=op, material_regions=regions, road_initial_z_m=road_z,
        road_final_z_m=road_z + travel, inflation_time=1.0, footprint_time=2.0,
    )
    ET.indent(root)
    return root, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--mesh-profile", choices=MESH_PROFILES, default="smoke")
    args = parser.parse_args()
    content = args.model.read_bytes()
    root, manifest = build_deck(json.loads(content), args.mesh_profile)
    args.out.mkdir(parents=True, exist_ok=True)
    manifest["model_input_sha256"] = sha256(content).hexdigest()
    with (args.out / "model.feb").open("xb") as stream:
        ET.ElementTree(root).write(stream, encoding="utf-8", xml_declaration=True)
    with (args.out / "mesh.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
