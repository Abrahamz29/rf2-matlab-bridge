"""M2. Compare the same as-built tyre with and without initial cord stretch."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys

from check_laminate import host
from check_platform import CONFIG, HOST_VERSION, NORMAL, require
from check_static import EXPORTER


def read_phases(path, width):
    """Keep the original, equilibrated, mounted, inflated and loaded states."""
    data = {}
    with path.open() as stream:
        time = None
        for line in stream:
            if line.startswith("*Time"):
                time = float(line.split("=")[1])
                if time in range(5):
                    require(time not in data, f"Repeated t={time} in {path}")
                    data[time] = {}
            elif time in data and not line.startswith("*") and line.strip():
                number, *fields = line.split(",")
                index = int(number)
                values = tuple(map(float, fields))
                require(index not in data[time] and len(values) == width and all(map(math.isfinite, values)),
                        f"Invalid data for id={index}, t={time} in {path}")
                data[time][index] = values
    require(list(data) == list(range(5)) and all(data.values()), f"Incomplete history in {path}")
    return list(data.values())


def simulate(model, case, profile, exe, env):
    print(f"Simulating {model} in {case}", flush=True)
    subprocess.run([sys.executable, "-B", EXPORTER, "--model", model, "--out", case,
                    "--mesh-profile", profile], check=True)
    (case / "config.xml").write_text(CONFIG)
    with (case / "console.txt").open("xb") as stream:
        result = subprocess.run([exe, "-config", "config.xml", "-i", "model.feb"],
                                cwd=case, env=env, stdin=subprocess.DEVNULL,
                                stdout=stream, stderr=subprocess.STDOUT, timeout=3600)
    require(result.returncode == 0, f"FEBio failed in {case}")


def difference(a, b):
    require(a.keys() == b.keys(), "Different node ids in comparison states")
    return max(math.dist(a[i][:3], b[i][:3]) for i in a)


def analyse(case, source, profile):
    mesh = json.loads((case / "mesh.json").read_text())
    text = (case / "console.txt").read_text(errors="replace")
    version = HOST_VERSION.search(text)
    require(version and version[1] == "4.13.0" and NORMAL.search(text), f"Incomplete run {case}")
    require(mesh["mesh_profile"] == profile and mesh["model_input_sha256"] == sha256(source).hexdigest(),
            f"Mismatched model at {case}")
    nodes = read_phases(case / "nodes.csv", 6)
    stress = read_phases(case / "stress.csv", 6)
    forces = read_phases(case / "forces.csv", 3)
    contacts = read_phases(case / "contact.csv", 1)
    expected_nodes = set(range(1, len(mesh["nodes"]) + 1))
    require(all(state.keys() == expected_nodes for state in nodes), "Missing tyre nodes")
    expected_elements = {ele["id"] for ele in mesh["elements"]}
    require(all(state.keys() == expected_elements for state in stress), "Missing element stresses")
    road = [next(iter(frame.values()))[2] for frame in forces]
    area = [next(iter(frame.values()))[0] for frame in contacts]
    require(max(map(abs, road[:4] + area[:4])) < 1e-8, "Unexpected road contact before loading")
    require(road[-1] > 0 and area[-1] > 0, "Missing footprint")
    original, free, mounted, inflated, loaded = nodes
    beads = mesh["bead_start"] + mesh["bead_end"]
    anchors = mesh["free_anchors"]
    require([a["dofs"] for a in anchors] == ["xyz", "yz", "z"], "Unexpected anchor constraints")
    for anchor in anchors:
        n = anchor["node_id"]
        for axis in anchor["dofs"]:
            i = "xyz".index(axis)
            require(abs(free[n][i] - original[n][i]) < 1e-10, f"Anchor {n} moved in {axis}")
    anchor_max = max(math.hypot(*free[a["node_id"]][3:]) for a in anchors)
    require(anchor_max < 1e-3, f"Initial anchor reactions too large: {anchor_max} N")
    mounted_error = max(math.dist(state[n][:3], original[n][:3])
                        for state in (mounted, inflated, loaded) for n in beads)
    require(mounted_error < 1e-9, f"Mounting mismatch {mounted_error} m")
    bead_force = math.fsum(loaded[n][5] for n in beads)
    imbalance = abs(road[-1] - bead_force) / road[-1]
    require(imbalance <= 5e-4, f"Bead and road loads differ by {imbalance*100:g}%")
    outside = {n for face in mesh["exterior"] for n in face}
    radii = [-min(state[n][2] for n in outside) for state in nodes]
    require(radii[3] > radii[4] and radii[4] + mesh["road_final_z_m"] > 0, "Invalid footprint")
    peak_stress = [max(abs(value) for row in frame.values() for value in row) for frame in stress]
    return nodes, dict(model_sha256=mesh["model_input_sha256"], febio_version=version[1],
                       free_motion_m=difference(free, original), anchor_max_N=anchor_max,
                       bead_mounting_error_m=mounted_error, peak_stress_component_Pa=peak_stress,
                       crown_radius_m=radii, road_Fz_N=road[-1], bead_Rz_N=bead_force,
                       imbalance_percent=100*imbalance, contact_area_m2=area[-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mesh-profile", default="tiny")
    parser.add_argument("--inspect", action="store_true", help="Only check previous results")
    args = parser.parse_args()
    out = args.out.resolve()
    source = args.model.read_bytes()
    zero = json.loads(source)
    require(zero["reference_geometry"] == "as_built_zero_pressure", "Expected an as-built model")
    fibers = [fiber for layer in zero["layers"] for fiber in layer.get("fibers", ())]
    require(any(fiber.get("prestrain", 0) > 0 for fiber in fibers), "No positive cord prestrain")
    for fiber in fibers:
        fiber["prestrain"] = 0
    control = out / "zero.json"
    control_source = json.dumps(zero, indent=2, allow_nan=False).encode("utf-8")
    if not args.inspect:
        exe, env = host(args.toolchain)
        out.mkdir(parents=True, exist_ok=True)
        with control.open("xb") as stream:
            stream.write(control_source)
        simulate(args.model, out / "prestrained", args.mesh_profile, exe, env)
        simulate(control, out / "zero", args.mesh_profile, exe, env)
    require(control.read_bytes() == control_source, "Control differs from model with zero initial stretch")
    actual, pre = analyse(out / "prestrained", source, args.mesh_profile)
    baseline, ref = analyse(out / "zero", control_source, args.mesh_profile)
    shifts = [difference(a, b) for a, b in zip(actual, baseline, strict=True)]
    require(shifts[0] < 1e-10 and ref["free_motion_m"] < 1e-8, "Reference geometry changed")
    require(min(shifts[1:]) > 1e-8, "Initial stretch has no persistent deformation effect")
    for i in (1, 2):
        require(ref["peak_stress_component_Pa"][i] < 1 and pre["peak_stress_component_Pa"][i] > 1,
                "Unloaded residual stresses inconsistent with the initial stretch")
    report = dict(status="passed", mesh_profile=args.mesh_profile, prestrained=pre,
                  zero=ref, max_configuration_difference_m=shifts,
                  delta_Fz_percent=100*(pre["road_Fz_N"] - ref["road_Fz_N"])/ref["road_Fz_N"])
    encoded = json.dumps(report, indent=2, allow_nan=False)
    if not args.inspect:
        (out / "report.json").write_text(encoded + "\n")
    print(encoded)


if __name__ == "__main__":
    main()
