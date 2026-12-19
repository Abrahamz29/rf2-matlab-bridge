"""Verify FEBio Lagrangian contact history, reactions and restart on a translating plane."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from check_laminate import host
from check_platform import AREA, DT, GAP, HOST_VERSION, add_step, contact_block, records, require, run
from check_prestrain import NODAL


KN, KT, MU = 1e9, 1e8, 0.6
DEPTH, Z = 1e-4, -0.1
ANGULAR, PROFILE = 2, 3
WRENCH = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
# Absolute road motion in metres. Opening clears the spring before normal re-entry.
PHASES = ("close", "slide", "unload", "open", "reclose")
ROAD_Y = (0, -0.001, -0.0009, -0.0009, -0.0009)
ROAD_Z = (GAP + DEPTH, GAP + DEPTH, GAP + DEPTH, 0, GAP + DEPTH)


def fixture():
    """Keep the contact face fixed. The opposite face remains free in z."""
    root = contact_block(False)
    for node in root.findall("Mesh/Nodes/node"):
        x, y, z = node.text.split(",")
        node.text = f"{x},{y},{float(z) + Z:.17g}"
    boundary = root.find("Boundary")
    boundary.clear()
    curves = root.find("LoadData")
    curves.clear()
    for group, dofs in (("block_xy", "xy"), ("base", "z"), ("fixed", "xyz")):
        for axis in dofs:
            bc = ET.SubElement(boundary, "bc", type="prescribed displacement", node_set=group)
            ET.SubElement(bc, "dof").text = axis
            value = ET.SubElement(bc, "value")
            value.text = "0"
            if group == "fixed" and axis in "yz":
                key = str(len(curves) + 1)
                value.set("lc", key)
                value.text = "1"
                curve = ET.SubElement(curves, "load_controller", id=key, type="loadcurve")
                ET.SubElement(curve, "interpolate").text = "LINEAR"
                ET.SubElement(curve, "extend").text = "CONSTANT"
                points = ET.SubElement(curve, "points")
                moves = ROAD_Y if axis == "y" else ROAD_Z
                for i, displacement in enumerate((0, *moves)):
                    ET.SubElement(points, "pt").text = f"{i*DT:.17g},{displacement:.17g}"

    contact = root.find("Contact/contact")
    contact.clear()
    contact.set("type", "tyre-lagrange-plane")
    contact.set("surface_pair", "tread_road")
    for key, value in (("penalty", KN), ("tangential_penalty", KT), ("fric_coeff", MU),
                       ("angular_subdivisions", ANGULAR), ("profile_subdivisions", PROFILE)):
        ET.SubElement(contact, key).text = str(value)
    log = root.find("Output/logfile")
    log.clear()
    data = ET.SubElement(log, "node_data", data=NODAL, file="states.txt")
    data.text = ",".join(map(str, range(1, 17)))
    steps = root.find("Step")
    steps.clear()
    add_step(steps, 1, "STATIC", 1)
    add_step(steps, 2, "DYNAMIC", 1)
    add_step(steps, 3, "DYNAMIC", 3)
    return root


def reference(i):
    # 100 kPa compression. Sliding caps the elastic extension at 0.6 mm,
    # then the 0.1 mm return removes 10 kPa without reversing the traction.
    closed = PHASES[i] != "open"
    area = AREA if closed else 0
    fy = area * (0, -60000, -50000, 0, 0)[i]
    fz = area * 100000
    # The uniformly loaded primary patch is centred at (5,5,-100) mm.
    points = 4*ANGULAR*PROFILE if closed else 0
    sliding = PHASES[i] == "slide"
    return dict(time=(i + 1)*DT, Fx=0, Fy=fy, Fz=fz, Mx=0.005*fz - Z*fy, My=-0.005*fz,
                Mz=0.005*fy, area0=area, stick=0 if sliding else points, slip=points if sliding else 0)


def markers(console, count):
    lines = re.findall(r"TYRE_LAGRANGE_CONTACT\b([^\r\n]*)", console)
    require(len(lines) == count, f"Expected {count} accepted states, got {len(lines)}")
    rows = []
    for line in lines:
        values = {k: float(v) for k, v in re.findall(r"(\w+)=(\S+)", line)}
        require(values.keys() >= reference(0).keys() and all(map(math.isfinite, values.values())),
                f"Invalid accepted contact record {line}")
        rows.append(values)
    return rows


def verify(case, rows):
    history = records(case / "states.txt", NODAL, 16, len(rows))
    result = {}
    for i, (state, observed) in enumerate(zip(history[1:], rows, strict=True)):
        phase = PHASES[i]
        expected = reference(i)
        for key, value in expected.items():
            tol = 1e-14 if key in ("time", "area0") else 1e-9
            require(abs(observed[key] - value) < tol,
                    f"{case.name}/{phase}: {key}={observed[key]}, expected {value}")
        # FEBio reactions at the four prescribed primary nodes independently
        # check the assembled residual, including its sign and spatial weights.
        motion_error, force_error = 0.0, 0.0
        for j, node in enumerate(state):
            target = (0, 0, 0) if j < 8 else (0, ROAD_Y[i], ROAD_Z[i])
            motion_error = max(motion_error, math.dist(node[:3], target))
            if j < 4:
                force = tuple(expected[k]/4 for k in WRENCH[:3])
                force_error = max(force_error, math.dist(node[3:], force))
        require(motion_error < 1e-10, f"{case.name}/{phase}: motion error {motion_error} m")
        require(force_error < 1e-7, f"{case.name}/{phase}: nodal reaction error {force_error} N")
        result[phase] = dict(expected=expected, observed=observed, max_nodal_error_N=force_error,
                             max_motion_error_m=motion_error)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    exe, env = host(args.toolchain)
    plugin = args.plugin.resolve(strict=True)
    digest = sha256(plugin.read_bytes()).hexdigest()
    out = args.out.resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        parser.error(f"Choose an empty result directory: {out}")
    path = out / "continuous"
    log = run(path, fixture(), exe, env, plugin)
    continuous = markers(log, len(PHASES))
    phases = verify(path, continuous)

    # The checkpoint holds the capped elastic shear. A restart which instead
    # initialises the spring to zero would predict +1 N at the return step.
    case = out / "checkpoint"
    deck = fixture()
    steps = deck.find("Step")
    tail = steps[-1]
    steps.remove(tail)
    prefix = markers(run(case, deck, exe, env, plugin, dump=True), 2)
    verify(case, prefix)
    archive = case / "state.dmp"
    checkpoint_hash = sha256(archive.read_bytes()).hexdigest()
    restart = ET.Element("febio_restart", version="4.0")
    ET.SubElement(restart, "Archive").text = archive.name
    ET.SubElement(restart, "Step").append(tail)
    resumed = run(case, restart, exe, env, plugin)
    restarted = prefix + markers(resumed, len(PHASES) - len(prefix))
    restart_phases = verify(case, restarted)
    changes = {key: max(abs(a[key]-b[key]) for a, b in zip(continuous, restarted, strict=True))
               for key in reference(0)}
    for key, error in changes.items():
        require(error < (1e-14 if key in ("time", "area0") else 1e-10),
                f"Restart changed {key} by {error}")
    require(checkpoint_hash == sha256(archive.read_bytes()).hexdigest(), "Checkpoint was overwritten")
    require(digest == sha256(plugin.read_bytes()).hexdigest(), "Plugin changed during validation")
    report = dict(status="passed", febio_version=HOST_VERSION.search(log)[1],
                  plugin_sha256=digest, checkpoint_sha256=checkpoint_hash,
                  continuous=phases, restarted=restart_phases, max_restart_differences=changes)
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(f"Passed {len(phases)} accepted contact states and restart after sliding")


if __name__ == "__main__":
    main()
