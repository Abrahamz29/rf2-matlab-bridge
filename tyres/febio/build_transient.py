"""Export an independent, prescribed-spin transient reference for FEBio 4.13.

The hub is stationary. Positive rotation about X moves the bottom of the
tyre towards +Y. Road speed is signed along that same axis. Static inflation
and loading precede physical time integration. A short run tests the workflow
only. Assess convergence over complete revolutions at constant speed.
"""

import argparse
from copy import deepcopy
from hashlib import sha256
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from build_rolling import tilt_road
from build_static import MESH_PROFILES, add_curve, build_deck as static_deck, element, value_in_range


def attach_rim(root, manifest, release_lateral):
    """Attach the bead sets to a fully prescribed rigid body at the hub."""
    materials = root.find("Material")
    rim_id = len(materials) + 1
    material = element(materials, "material", id=rim_id, name="Rim", type="rigid body")
    element(material, "density", 1000)
    element(material, "override_com", 1)
    element(material, "center_of_mass", (0, 0, 0))

    # A small central HEX8 supplies a nondegenerate rigid body. Its mass is
    # arbitrary and never used to infer tyre forces. All six DOFs are driven.
    mesh = root.find("Mesh")
    road = mesh.find("Nodes[@name='RoadNodes']")
    first = int(road[-1].get("id")) + 1
    half = 0.1 * min(math.hypot(y, z) for _, y, z in manifest["nodes"])
    nodes = ET.Element("Nodes", name="RimNodes")
    mesh.insert(list(mesh).index(road) + 1, nodes)
    for z in (-1, 1):
        for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            element(nodes, "node", (half*x, half*y, half*z), id=first+len(nodes))
    road_group = mesh.find("Elements[@name='RoadDomain']")
    group = ET.Element("Elements", type="hex8", name="RimDomain")
    mesh.insert(list(mesh).index(road_group) + 1, group)
    element(group, "elem", tuple(range(first, first+8)), id=int(road_group[0].get("id")) + 1)
    element(root.find("MeshDomains"), "SolidDomain", name="RimDomain", mat="Rim")
    boundary = root.find("Boundary")
    boundary.clear()
    element(element(boundary, "bc", type="rigid", node_set="Beads"), "rb", "Rim")
    rigid = root.find("Rigid")
    fixed_road = rigid.find("rigid_bc")
    fixed_road.remove(fixed_road.find("Ry_dof"))
    if release_lateral:
        fixed_road.remove(fixed_road.find("Rx_dof"))
    fixed_rim = element(rigid, "rigid_bc", type="rigid_fixed")
    element(fixed_rim, "rb", "Rim")
    for direction in "xyzvw":
        element(fixed_rim, f"R{direction}_dof", 1)
    return rim_id


def motion_curve(controllers, speed, start, ramp, offset=0):
    """Integral of a half-cosine velocity ramp, followed by linear travel."""
    ident = len(controllers) + 1
    since_start = f"(t-{start:.16g})"
    since_hold = f"(t-{start+ramp:.16g})"
    elapsed = f"(({since_start}+abs({since_start}))/2)"
    full_speed = f"(({since_hold}+abs({since_hold}))/2)"
    rising = f"({elapsed}-{full_speed})"
    scale = ramp / math.pi
    ramp_travel = f"0.5*({rising}-{scale:.16g}*sin({rising}/{scale:.16g}))"
    controller = element(controllers, "load_controller", id=ident, type="math")
    element(controller, "math", f"({offset:.16g})+({speed:.16g})*({ramp_travel}+{full_speed})")
    return ident


def prescribe(rigid, body, axis, value, controller=None):
    kind = "rigid_rotation" if axis == "Ru" else "rigid_displacement"
    bc = element(rigid, "rigid_bc", type=kind)
    element(bc, "rb", body)
    element(bc, "dof", axis)
    element(bc, "relative", 0)
    element(bc, "value", value, **({"lc": controller} if controller is not None else {}))


def dynamic_step(steps, name, duration, max_dt, rhoi):
    count = max(1, math.ceil(duration / max_dt - 1e-10))
    dt = duration / count
    step = element(steps, "step", id=len(steps) + 1, name=name)
    control = element(step, "Control")
    element(control, "analysis", "DYNAMIC")
    element(control, "time_steps", count)
    element(control, "step_size", dt)
    element(control, "plot_level", "PLOT_STEP_FINAL")
    element(control, "output_level", "OUTPUT_MAJOR_ITRS")
    solver = element(control, "solver")
    for key, value in (("symmetric_stiffness", 0), ("max_refs", 25), ("dtol", 0.001),
                       ("rtol", 0.0005), ("etol", 0.001), ("min_residual", 1e-8), ("rhoi", rhoi)):
        element(solver, key, value)
    element(element(solver, "qn_method", type="Broyden"), "max_ups", 10)
    adaptive = element(control, "time_stepper")
    for key, value in (("dtmin", dt/100), ("dtmax", dt), ("max_retries", 12), ("opt_iter", 9)):
        element(adaptive, key, value)
    return element(step, "Rigid")


def build_deck(config, mesh_profile, *, sectors=None, profile_intervals=None,
               angular_speed=20.0, road_x=0.0, road_y=6.1, camber_deg=0.0, mu=0.0, ramp_s=0.02, hold_s=0.01,
               dt_s=0.005, rhoi=0.5, frictionless_road_normal=False, ramp_friction=False, lagrange_plane=False,
               tangential_penalty=2e8, contact_angular_subdivisions=1, contact_profile_subdivisions=1):
    if config["reference_geometry"] != "mounted_zero_pressure":
        raise ValueError("The transient reference needs a mounted zero-pressure geometry")
    if angular_speed == 0 or not all(map(math.isfinite, (angular_speed, road_x, road_y))):
        raise ValueError("A finite nonzero spin and finite road speed are required")
    value_in_range(mu, "friction coefficient", 0, True)
    if lagrange_plane and frictionless_road_normal:
        raise ValueError("Choose one transient contact formulation")
    if frictionless_road_normal and mu != 0:
        raise ValueError("FEBio's facet-on-facet contact in this reference is frictionless")
    quadrature = {"angular_subdivisions": contact_angular_subdivisions, "profile_subdivisions": contact_profile_subdivisions}
    if lagrange_plane:
        value_in_range(tangential_penalty, "tangential penalty stiffness", 0)
        if any(type(n) is not int or n < 1 for n in quadrature.values()):
            raise ValueError("Contact quadrature subdivisions must be a positive integer")
    elif any(n != 1 for n in quadrature.values()):
        raise ValueError("Contact quadrature subdivisions require --lagrange-plane")
    for label, value in (("ramp_s", ramp_s), ("hold_s", hold_s), ("dt_s", dt_s)):
        value_in_range(value, label, 0)
    if not (0 <= rhoi <= 1 or rhoi == -2):
        raise ValueError("Use a spectral radius between zero and one or FEBio's -2 option")
    n, _, m = MESH_PROFILES[mesh_profile]
    settings = dict(sectors=n if sectors is None else sectors, near_sectors=0,
                    profile_intervals=m if profile_intervals is None else profile_intervals)
    root, manifest = static_deck(config, mesh_profile, mesh_override=settings)
    start = manifest["footprint_time"]
    road_id = int(root.find("Material/material[@name='Road']").get("id"))
    rim_id = attach_rim(root, manifest, release_lateral=road_x != 0)
    # The road stays centred at y=0 initially and spans the entire run.
    equivalent_travel_time = 0.5*ramp_s + hold_s
    travel_x, travel_y = road_x * equivalent_travel_time, road_y * equivalent_travel_time
    for node in root.findall("Mesh/Nodes[@name='RoadNodes']/node"):
        x, y, z = map(float, node.text.split(","))
        x += math.copysign(abs(travel_x), x)
        y += math.copysign(abs(travel_y), y)
        node.text = f"{x},{y},{z}"
    tilt_road(root, manifest, config, camber_deg)
    sine, _, cosine = manifest["road_normal"]
    plate_z = manifest["operating_point"]["plate_travel_m"] / cosine
    contact = root.find("Contact/contact")
    if lagrange_plane:
        contact.set("type", "tyre-lagrange-plane")
        for parameter in list(contact):
            if parameter.tag not in ("penalty", "fric_coeff"):
                contact.remove(parameter)
        contact.find("fric_coeff").text = str(mu)
        element(contact, "tangential_penalty", tangential_penalty)
        for direction, n in quadrature.items():
            if n > 1:
                element(contact, direction, n)
    elif frictionless_road_normal:
        # Facet-on-facet integrates over the tyre facets and takes the road normal.
        contact.set("type", "sliding-facet-on-facet")
        contact.remove(contact.find("symmetric_stiffness"))
        contact.remove(contact.find("fric_coeff"))
        contact.find("search_radius").text = "0"
    else:
        contact.find("fric_coeff").text = str(mu)
    controllers = root.find("LoadData")
    longitudinal = motion_curve(controllers, road_y, start, ramp_s)
    lateral = motion_curve(controllers, cosine*road_x, start, ramp_s) if road_x else None
    vertical = motion_curve(controllers, -sine*road_x, start, ramp_s, offset=plate_z) if sine and road_x else None
    rotation = motion_curve(controllers, angular_speed, start, ramp_s)
    if (ramp_friction or lagrange_plane) and mu > 0:
        friction = len(controllers) + 1
        add_curve(controllers, friction, ((0, 0), (start, 0), (start + ramp_s, 1), (start + ramp_s + hold_s, 1)))
        contact.find("fric_coeff").set("lc", str(friction))
    steps = root.find("Step")
    for step in steps:
        rigid = step.find("Rigid")
        prescribe(rigid, "Road", "y", 0)
        if lateral is not None:
            prescribe(rigid, "Road", "x", 0)
        prescribe(rigid, "Rim", "Ru", 0)
    for name, duration in (("Spinup", ramp_s), ("Constant speed", hold_s)):
        rigid = dynamic_step(steps, name, duration, dt_s, rhoi)
        prescribe(rigid, "Road", "z", plate_z if vertical is None else 1, vertical)
        prescribe(rigid, "Road", "y", 1, longitudinal)
        if lateral is not None:
            prescribe(rigid, "Road", "x", 1, lateral)
        prescribe(rigid, "Rim", "Ru", 1, rotation)

    log = root.find("Output/logfile")
    log.clear()
    element(log, "rigid_body_data", (road_id, rim_id), data="x;y;z;vx;vy;vz;omx;omy;omz",
            name="rigid_kinematics", file="rigid_kinematics.csv", delim=",")
    if not lagrange_plane:
        element(log, "rigid_body_data", (road_id, rim_id), data="Fx;Fy;Fz;Mx;My;Mz",
                name="rigid_reactions", file="rigid_reactions.csv", delim=",")
        element(log, "surface_data", data="contact area", surface="TyreOutside",
                name="contact_area", file="contact.csv", delim=",")
    manifest["transient"] = dict(
        roll_start_s=start, ramp_s=ramp_s, ramp_end_s=start + ramp_s, hold_s=hold_s,
        end_s=start + ramp_s + hold_s, period_s=math.tau / abs(angular_speed), dt_s=dt_s,
        angular_speed_rad_s=angular_speed, road_x_m_s=road_x, road_y_m_s=road_y,
        road_displacement_m=travel_y, road_lateral_displacement_m=travel_x,
        contact=contact.get("type"), mu=mu,
        road_id=road_id, rim_id=rim_id, rhoi=rhoi,
    )
    if (ramp_friction or lagrange_plane) and mu > 0:
        manifest["transient"]["friction_activation"] = "linear_during_spinup"
    if lagrange_plane:
        manifest["transient"].update(quadrature, tangential_penalty_pa_per_m=tangential_penalty)
    ET.indent(root)
    return root, manifest


def build_resume_deck(model):
    # FEBio 4.13 restores the math controller parameters from the archive.
    # Replacing the controllers via LoadData also initializes their expressions.
    restart = ET.Element("febio_restart", version="4.0")
    element(restart, "Archive", "state.dmp")
    controls = element(restart, "LoadData")
    controls.extend(deepcopy(model.findall("LoadData/load_controller[@type='math']")))
    ET.indent(restart)
    return restart


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--mesh-profile", choices=MESH_PROFILES, default="tiny")
    parser.add_argument("--sectors", type=int)
    parser.add_argument("--profile-intervals", type=int)
    parser.add_argument("--angular-speed", type=float, default=20.0, help="rad/s about +X")
    parser.add_argument("--road-x", type=float, default=0.0, help="m/s towards the road-frame left axis")
    parser.add_argument("--road-y", type=float, default=6.1, help="m/s towards +Y")
    parser.add_argument("--camber-deg", type=float, default=0.0)
    parser.add_argument("--mu", type=float, default=0.0)
    parser.add_argument("--ramp-friction", action="store_true", help="Introduce friction during spin-up from a frictionless footprint")
    contact = parser.add_mutually_exclusive_group()
    contact.add_argument("--frictionless-road-normal", action="store_true", help="Use FEBio facet-on-facet contact with the road normal and zero friction")
    contact.add_argument("--lagrange-plane", action="store_true", help="Integrate scalar Coulomb contact in physical time at Lagrangian material points. Requires the tyre plugin.")
    parser.add_argument("--tangential-penalty", type=float, default=2e8, help="Lagrange-plane tangential penalty in Pa/m")
    parser.add_argument("--contact-angular-subdivisions", type=int, default=1)
    parser.add_argument("--contact-profile-subdivisions", type=int, default=1)
    parser.add_argument("--ramp-s", type=float, default=0.02)
    parser.add_argument("--hold-s", type=float, default=0.01)
    parser.add_argument("--dt-s", type=float, default=0.005, help="Maximum dynamic time step")
    parser.add_argument("--rhoi", type=float, default=0.5)
    args = vars(parser.parse_args())
    source = args.pop("model").read_bytes()
    out = args.pop("out")
    root, manifest = build_deck(json.loads(source), **args)
    manifest["model_input_sha256"] = sha256(source).hexdigest()
    out.mkdir(parents=True, exist_ok=True)
    with (out / "model.feb").open("xb") as stream:
        ET.ElementTree(root).write(stream, encoding="utf-8", xml_declaration=True)
    with (out / "resume.feb").open("xb") as stream:
        ET.ElementTree(build_resume_deck(root)).write(stream, encoding="utf-8", xml_declaration=True)
    with (out / "mesh.json").open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
