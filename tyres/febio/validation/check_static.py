"""M1. Check deck geometry and materials, then verify a native tyre inflation and stamp."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree as ET

from check_laminate import host
from check_platform import CONFIG, HOST_VERSION, NORMAL, require


EXPORTER = Path(__file__).resolve().parents[1] / "build_static.py"


def close(x, y, label, tol=1e-9):
    require(math.isclose(x, y, rel_tol=tol, abs_tol=1e-12), f"{label}: {x} vs {y}")


def vector(item):
    return tuple(map(float, item.text.split(",")))


def tangent(coords, pairs):
    v = [sum(coords[b][d] - coords[a][d] for a, b in pairs) for d in range(3)]
    return [component/math.hypot(*v) for component in v]


def sector_volume(points):
    """First radial moment of the meridian quadrilateral times the chord factor."""
    section = [(points[i][0], math.hypot(*points[i][1:])) for i in (0, 3, 7, 4)]
    moment = sum((r+s) * (x*s - y*r) for (x, r), (y, s) in
                 zip(section, section[1:] + section[:1])) / 6
    _, a, b = points[0]
    _, c, d = points[1]
    return moment * (a*d - b*c) / (math.hypot(a, b) * math.hypot(c, d))


def material_at(points, temperature):
    if len(points) == 1:
        return points[0]
    for left, right in zip(points, points[1:]):
        lo, hi = left["temperature_k"], right["temperature_k"]
        if lo <= temperature <= hi:
            return {k: (left[k]*(hi-temperature) + right[k]*(temperature-lo))/(hi-lo)
                    for k in ("density_kg_m3", "c1_pa", "c2_pa", "bulk_pa")}
    raise ValueError(f"No rubber data at {temperature} K")


def check_deck(case, config, mesh):
    deck = ET.parse(case / "model.feb").getroot()
    nodes = mesh["nodes"]
    for point in deck.findall("Mesh/Nodes/node"):
        i = int(point.get("id")) - 1
        if i < len(nodes):
            close(math.dist(nodes[i], vector(point)), 0, "deck coordinates")
    layers = config["layers"]
    fractions = mesh["fractions"]
    expected = [0.0]
    owners = []
    for index, layer in enumerate(layers):
        count = layer.get("subdivisions", 1)
        for _ in range(count):
            expected.append(expected[-1] + layer["thickness_fraction"]/count)
            owners.append(index)
    for x, y in zip(expected, fractions, strict=True):
        close(x, y, "layer boundaries")
    for p in config["profile"]:
        j = mesh["stations"].index(p["s"])
        for side, k in (("inner_m", 0), ("outer_m", len(fractions)-1)):
            x, y, z = nodes[j*len(fractions) + k]
            close(math.dist([x, math.hypot(y, z)], p[side]), 0, side)
    temperature = config["operating_point"]["temperature_k"]
    volume, mass, reinforced = 0.0, 0.0, 0
    checked = set()
    for region in mesh["material_regions"]:
        name = region["domain"]
        group = deck.find(f"Mesh/Elements[@name='{name}']")
        material = deck.find(f"Material/material[@name='{name}']")
        axes = deck.find(f"MeshData/ElementData[@elem_set='{name}']")
        rubber = material_at(config["rubbers"][region["rubber"]], temperature)
        density = float(material.findtext("density"))
        close(density, rubber["density_kg_m3"], "density")
        close(float(material.findtext("k")), rubber["bulk_pa"], "bulk modulus")
        for key in ("c1", "c2"):
            close(float(material.findtext(".//" + key)), rubber[key + "_pa"], key)
        families = material.findall("solid[@type='fiber-pow-linear-uncoupled']")
        for law, source in zip(families, region["fiber_families"], strict=True):
            angle = math.radians(source["angle_deg"])
            close(math.dist(vector(law.find("fiber")), (math.cos(angle), math.sin(angle), 0)), 0,
                  "local cord angle")
            close(float(law.findtext("E")), source["effective_modulus_pa"], "cord stiffness")
            close(float(law.findtext("lam0")), source["toe_stretch"], "cord transition")
            close(float(law.findtext("beta")), source.get("toe_exponent", 2), "cord exponent")
        for idx, entry in enumerate(group):
            eid = int(entry.get("id"))
            ele = mesh["elements"][eid - 1]
            ids = list(map(int, entry.text.split(",")))
            require(eid not in checked and ids == ele["nodes"], f"Duplicate or changed element {eid}")
            checked.add(eid)
            require(owners[ele["k"]] == ele["layer"], f"Wrong ply depth {eid}")
            ply = layers[ele["layer"]]
            j = ele["j"]
            s = (mesh["stations"][j] + mesh["stations"][j+1])/2
            active = ply.get("start_s", 0) <= s < ply.get("end_s", 1)
            expected_rubber = ply["rubber"] if active else ply["fill_rubber"]
            expected_fibers = ply.get("fibers", []) if active else []
            require(region["layer"] == ply["name"] and region["rubber"] == expected_rubber
                    and region["fiber_families"] == expected_fibers, f"Wrong ply assignment {eid}")
            pts = [nodes[node-1] for node in ids]
            dv = sector_volume(pts)
            require(dv > 0, f"Nonpositive volume at {eid}")
            volume += dv
            mass += density * dv
            if families:
                reinforced += 1
                circ = tangent(pts, [(0, 1), (3, 2), (4, 5), (7, 6)])
                meridian = tangent(pts, [(0, 3), (1, 2), (4, 7), (5, 6)])
                require(int(axes[idx].get("lid")) == idx + 1, f"Wrong local axis index {eid}")
                close(math.dist(vector(axes[idx].find("a")), circ), 0, "circumferential axis")
                close(math.dist(vector(axes[idx].find("d")), meridian), 0, "meridian axis")
    require(len(checked) == len(mesh["elements"]) and mass > 0, "Incomplete material coverage")
    close(volume, mesh["volume_m3"], "tyre volume")
    return dict(elements=len(checked), reinforced_elements=reinforced, nodes=len(nodes),
                volume_m3=volume, mass_kg=mass, min_jacobian_m3=mesh["min_jacobian_m3"])


def states(path, columns):
    """Keep only the three physical comparison states, independent of automatic stepping."""
    times = (0.0, 1.0, 2.0)
    frames = {}
    with path.open() as stream:
        time = None
        for line in stream:
            if line.startswith("*Time"):
                time = float(line.split("=")[1])
                if time in times:
                    require(time not in frames, f"Repeated t={time} in {path}")
                    frames[time] = {}
            elif time in times and line.strip() and not line.startswith("*"):
                index, *values = line.strip().split(",")
                values = tuple(map(float, values))
                require(len(values) == columns and all(map(math.isfinite, values)), f"Invalid {path}")
                frames[time][int(index)] = values
    require(tuple(frames) == times and all(frames.values()), f"Incomplete state history in {path}")
    return tuple(frames.values())


def check_response(case, mesh):
    initial, inflated, loaded = states(case / "nodes.csv", 6)
    forces = states(case / "forces.csv", 3)
    contacts = states(case / "contact.csv", 1)
    ids = set(range(1, len(mesh["nodes"]) + 1))
    require(initial.keys() == inflated.keys() == loaded.keys() == ids, "Missing node data")
    beads = mesh["bead_start"] + mesh["bead_end"]
    for state in (inflated, loaded):
        require(max(math.dist(state[n][:3], initial[n][:3]) for n in beads) < 1e-10,
                "Bead moved during inflation or vertical loading")
    f0, fi, fz = (next(iter(f.values()))[2] for f in forces)
    a0, ai, area = (next(iter(f.values()))[0] for f in contacts)
    require(max(map(abs, (a0, ai, f0, fi))) < 1e-8, "Unexpected road contact during inflation")
    require(fz > 0 and area > 0, "Missing compressive footprint")
    outside = {n for face in mesh["exterior"] for n in face}
    r0, ri, rl = (-min(state[n][2] for n in outside) for state in (initial, inflated, loaded))
    penetration = mesh["road_final_z_m"] + rl
    require(ri > rl and ri < -mesh["road_initial_z_m"] and penetration > 0,
            "Invalid inflation, road contact or crown displacement")
    # The pressure acts opposite the oriented quad's area vector. In vertical
    # equilibrium the two circular bead boundaries contribute zero projected area.
    def vertical_area(face):
        a, b, c, d = (loaded[n] for n in face)
        return ((c[0]-a[0])*(d[1]-b[1]) - (c[1]-a[1])*(d[0]-b[0]))/2

    pressure = mesh["operating_point"]["gauge_pressure_pa"]
    cavity_fz = -pressure * math.fsum(map(vertical_area, mesh["inside"]))
    bead_rz = math.fsum(loaded[n][5] for n in beads)
    error = abs(fz + cavity_fz - bead_rz)
    require(abs(cavity_fz) < 1e-5 and error < max(1e-3, 5e-4*fz),
            f"Vertical imbalance, road={fz} N, pressure={cavity_fz} N, bead={bead_rz} N")
    return dict(unloaded_radius_m=r0, inflated_radius_m=ri, loaded_radius_m=rl,
                deflection_m=ri-rl, penetration_m=penetration, Fz_N=fz,
                contact_area_m2=area, bead_Rz_N=bead_rz, pressure_Fz_N=cavity_fz,
                imbalance_percent=100 * error / fz)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mesh-profile", default="smoke", choices=("tiny", "smoke", "fast", "standard", "reference"))
    parser.add_argument("--inspect", action="store_true", help="Only check an existing solver run")
    args = parser.parse_args()
    case = args.out.resolve()
    if not args.inspect:
        exe, env = host(args.toolchain)
        subprocess.run([sys.executable, "-B", EXPORTER, "--model", args.model,
                        "--out", case, "--mesh-profile", args.mesh_profile], check=True)
    mesh = json.loads((case / "mesh.json").read_text())
    source = args.model.read_bytes()
    require(sha256(source).hexdigest() == mesh["model_input_sha256"]
            and mesh["mesh_profile"] == args.mesh_profile, "Different model or discretization")
    report = check_deck(case, json.loads(source), mesh)
    console = case / "console.txt"
    if not args.inspect:
        (case / "config.xml").write_text(CONFIG)
        with console.open("xb") as stream:
            result = subprocess.run([exe, "-config", "config.xml", "-i", "model.feb"],
                                    cwd=case, env=env, stdin=subprocess.DEVNULL,
                                    stdout=stream, stderr=subprocess.STDOUT, timeout=3600)
        require(not result.returncode, f"FEBio failed, see {console}")
    text = console.read_text(errors="replace")
    version = HOST_VERSION.search(text)
    require(version and version[1] == "4.13.0" and NORMAL.search(text), f"Incomplete run {console}")
    report.update(check_response(case, mesh), status="passed", febio_version=version[1],
                  model=mesh["name"], mesh_profile=args.mesh_profile, model_sha256=mesh["model_input_sha256"])
    encoded = json.dumps(report, indent=2, allow_nan=False)
    if not args.inspect:
        (case / "report.json").write_text(encoded + "\n")
    print(encoded)


if __name__ == "__main__":
    main()
