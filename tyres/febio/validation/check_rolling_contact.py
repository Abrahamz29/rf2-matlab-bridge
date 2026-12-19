"""M4. Resolve steady Coulomb tractions on an exactly prescribed flat footprint."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
from xml.etree import ElementTree as ET

from check_laminate import host
from check_platform import add_step, records, require, run
from check_prestrain import NODAL

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_static import add_material, element, surface
from mesh import build_mesh


N = 64
R, WIDTH = 0.1, 0.01  # metres
H = math.tau/N
KN, KT = 2e9, 2e8  # Pa per metre
MU = 0.6
DEPTH = 1e-4
# Speed [rad/s], road velocity in the hub frame [m/s], penetration [m].
# On the flat strip the material velocity is exactly (0, R*omega).
CASES = {
    "clear": (20, (0, 1.92), -DEPTH),
    "matched": (20, (0, 2.0), DEPTH),
    "stick": (20, (0, 1.98), DEPTH),
    "partial": (20, (0, 1.92), DEPTH),
    "deep": (20, (0, 1.92), 4*DEPTH),
    "braking": (20, (0, 2.08), DEPTH),
    "combined": (20, (-0.24, 1.68), DEPTH),
    "reverse": (-20, (0, -1.92), DEPTH),
}


def fixture(omega, road, depth):
    ring = build_mesh({
        "profile": [{"s": 0, "inner_m": [-WIDTH/2, R-0.01], "outer_m": [-WIDTH/2, R]},
                    {"s": 1, "inner_m": [WIDTH/2, R-0.01], "outer_m": [WIDTH/2, R]}],
        "layers": [{"name": "Hoop", "rubber": "rubber", "thickness_fraction": 1}],
        "mesh": {"sectors": N, "profile_intervals": 1},
    })
    root = ET.Element("febio_spec", version="4.0")
    element(root, "Module", type="solid")
    rubber = dict(density_kg_m3=1100, c1_pa=5e5, c2_pa=0, bulk_pa=1e8)
    add_material(element(root, "Material"), 1, "rubber", rubber, [], {})
    mesh = element(root, "Mesh")
    nodes = element(mesh, "Nodes", name="ring")
    for i, point in enumerate(ring.nodes, 1):
        element(nodes, "node", point, id=i)
    plate = list(range(len(ring.nodes)+1, len(ring.nodes)+9))
    for i, z in enumerate((-R+depth-0.01, -R+depth)):
        for j, (x, y) in enumerate(((-1, -1), (1, -1), (1, 1), (-1, 1))):
            element(nodes, "node", (x*R, y*R, z), id=plate[4*i+j])
    cells = element(mesh, "Elements", type="hex8", name="ring_cells")
    for cell in ring.elements:
        element(cells, "elem", cell.nodes, id=cell.id)
    plate_cells = element(mesh, "Elements", type="hex8", name="plate_cells")
    element(plate_cells, "elem", plate, id=len(ring.elements)+1)
    domains = element(root, "MeshDomains")
    element(domains, "SolidDomain", name="ring_cells", mat="rubber", type="tyre-ale-three-field")
    element(domains, "SolidDomain", name="plate_cells", mat="rubber", type="three-field-solid")
    boundary = element(root, "Boundary")
    element(mesh, "NodeSet", plate, name="road_nodes")
    fixed = element(boundary, "bc", type="zero displacement", node_set="road_nodes")
    for axis in "xyz":
        element(fixed, axis + "_dof", 1)

    # Translate whole meridians. The four central facets have z=-R and
    # y=R*theta, so both penetration and velocity are constant. All Gauss
    # points on adjacent ramps remain out of contact.
    prescribed = defaultdict(list)
    for i, theta in enumerate(ring.angles):
        in_strip = abs(i - N//2) <= 2
        dy = R*(theta-math.sin(theta)) if in_strip else 0
        dz = R*(math.cos(theta)-1) if in_strip else 0
        for j in (0, 1):
            for k in (0, 1):
                node = ring.node_id(i, j, k)
                # Leave one remote inner degree of freedom for the FE solve.
                if node != 1:
                    prescribed["x", 0].append(node)
                prescribed["y", dy].append(node)
                prescribed["z", dz].append(node)
    for i, ((axis, value), ids) in enumerate(prescribed.items()):
        group = f"field{i}"
        element(mesh, "NodeSet", ids, name=group)
        bc = element(boundary, "bc", type="prescribed displacement", node_set=group)
        element(bc, "dof", axis)
        element(bc, "value", value)
    # Put the input-list seam in the footprint. Transport must still start at
    # the leading edge, regardless of which facet is listed first.
    surface(mesh, "tread", ring.exterior[N//2:] + ring.exterior[:N//2])
    surface(mesh, "road", (plate[4:],))
    pair = element(mesh, "SurfacePair", name="tread_road")
    element(pair, "primary", "tread")
    element(pair, "secondary", "road")
    contact = element(element(root, "Contact"), "contact", type="tyre-ale-plane", surface_pair="tread_road")
    for key, value in (("penalty", KN), ("tangential_penalty", KT), ("fric_coeff", MU),
                       ("road_x", road[0]), ("road_y", road[1])):
        element(contact, key, value)
    logger = element(element(root, "Output"), "logfile")
    element(logger, "node_data", list(range(1, len(ring.nodes)+1)), data=NODAL, file="ring.txt")
    add_step(element(root, "Step"), 1, "STATIC", 1)
    solver = root.find("Step/step/Control/solver")
    solver.set("type", "tyre-steady-rolling")
    solver.find("min_residual").text = "1e-12"
    element(solver, "angular_speed", omega)
    return root, ring


def reference(ring, omega, road, depth, mu=MU):
    """Closed-form ramp to the Coulomb limit, with two identical tread lanes."""
    dt = H/(2*abs(omega))
    vx, vy = -road[0], R*omega - road[1]
    speed = math.hypot(vx, vy)
    p = KN * max(0, depth)
    cap = mu * p
    area = WIDTH * 2*R * math.sin(H/2) / 4
    direction = 1 if omega > 0 else -1
    expected = [[0.0]*3 for _ in ring.nodes]
    shear = []
    slip = 0
    dissipation = 0
    for q in range(8 if p else 0):
        # Under constant speed, shear grows linearly with travelled time,
        # then stays at mu*p. Excess distance is irreversibly dissipated.
        traction = min(cap, KT * speed * dt * (q+1))
        shear.append(traction)
        tx, ty = (-traction*vx/speed, -traction*vy/speed) if speed else (0, 0)
        excess_speed = max(0, min(speed, speed*(q+1) - cap/(KT*dt)))
        slip += 2 * int(excess_speed > 0)
        dissipation += 2 * area * traction * excess_speed
        # Consistent nodal loads, integrating the two lanes over the width.
        i = N//2 + direction*(q//2 - 2)
        t = 0.5 + (2*(q % 2)-1)/(2*math.sqrt(3))
        for side in (0, 1):
            for sector, weight in ((i, 1-t), (i+direction, t)):
                node = ring.node_id(sector, side, 1)
                for d, tau in enumerate((tx, ty, p)):
                    expected[node-1][d] += tau * weight * area
    fx, fy, fz = (sum(row[i] for row in expected) for i in range(3))
    values = dict(Fx=fx, Fy=fy, Fz=fz, Mx=R*fy, area0=area*len(shear)*2,
                  max_penetration=max(0, depth), stick=len(shear)*2-slip,
                  slip=slip, dissipation_W=dissipation)
    return values, expected, shear


def check_case(case, inputs, exe, env, plugin, clear):
    deck, ring = fixture(*inputs)
    expected, nodal, shear = reference(ring, *inputs)
    log = run(case, deck, exe, env, plugin)
    require("TYRE_ALE_CONTACT_TANGENT" in log, "Missing rolling contact tangent")
    rows = re.findall(r"TYRE_ALE_CONTACT_RESIDUAL (.*)", log)
    require(rows, "Missing rolling contact output")
    measured = {key: float(value) for key, value in re.findall(r"(\w+)=(\S+)", rows[-1])}
    for key, target in expected.items():
        require(math.isclose(measured[key], target, rel_tol=1e-7, abs_tol=1e-8),
                f"{case.name} {key}: {measured[key]} vs {target}")
    require(math.hypot(measured["Fx"], measured["Fy"]) <= MU*measured["Fz"] + 1e-8,
            "Coulomb bound violated")
    require(measured["dissipation_W"] >= -1e-12, "Negative sliding dissipation")
    _, state = records(case / "ring.txt", NODAL, len(ring.nodes), 1)
    # Subtract identical constrained-ring deformations with the road clear,
    # isolating contact from elastic and centrifugal reactions at every node.
    if clear is None:
        clear = state
    max_error = max(abs(row[d+3] - ref[d+3] - force[d]) for d in range(3)
                    for row, ref, force in zip(state, clear, nodal, strict=True))
    require(max_error < 1e-5, f"{case.name} nodal reaction mismatch {max_error} N")
    return dict(observed=measured, expected=expected, max_nodal_error_N=max_error,
                shear_magnitude_Pa=shear), clear


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    exe, env = host(args.toolchain)
    plugin = args.plugin.resolve(strict=True)
    out = args.out.resolve()
    clear = None
    results = {}
    for name, inputs in CASES.items():
        results[name], clear = check_case(out/name, inputs, exe, env, plugin, clear)
        print(results[name]["observed"], flush=True)
    report = dict(status="passed", cases=results, plugin_sha256=sha256(plugin.read_bytes()).hexdigest())
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
