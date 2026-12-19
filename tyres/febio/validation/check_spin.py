"""M3. Verify traction-free ring expansion against FEBio and thin-hoop theory."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

from check_laminate import host
from check_platform import add_step, records, require, run
from check_prestrain import NODAL, restrain

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_static import add_material, element, surface
from mesh import build_mesh


RADIUS = 0.1  # m
RHO = 1100.0  # kg/m^3
BULK = 1e8  # Pa
SHEAR = 1e6  # Pa
OMEGA = 20.0  # rad/s
SECTORS = (24, 48, 96)


def membrane_limit(omega):
    # Equilibrium of a differential hoop section: sigma_theta = rho * omega² * R².
    young = 9*BULK*SHEAR / (3*BULK + SHEAR)
    return RHO * omega**2 * RADIUS**3 / young


def ring(sectors, omega, ale):
    mesh = build_mesh({
        "profile": [{"s": 0, "inner_m": [-0.005, RADIUS-0.001], "outer_m": [-0.005, RADIUS+0.001]},
                    {"s": 1, "inner_m": [0.005, RADIUS-0.001], "outer_m": [0.005, RADIUS+0.001]}],
        "layers": [{"name": "Hoop", "rubber": "rubber", "thickness_fraction": 1}],
        "mesh": {"sectors": sectors, "profile_intervals": 2},
    })
    root = ET.Element("febio_spec", version="4.0")
    element(root, "Module", type="solid")
    rubber = dict(density_kg_m3=RHO, c1_pa=SHEAR/2, c2_pa=0, bulk_pa=BULK)
    add_material(element(root, "Material"), 1, "rubber", rubber, [], {})
    geometry = element(root, "Mesh")
    nodes = element(geometry, "Nodes", name="ring")
    for i, point in enumerate(mesh.nodes, 1):
        element(nodes, "node", point, id=i)
    cells = element(geometry, "Elements", type="hex8", name="hoop")
    for cell in mesh.elements:
        element(cells, "elem", cell.nodes, id=cell.id)
    kind = "tyre-ale-three-field" if ale else "three-field-solid"
    element(element(root, "MeshDomains"), "SolidDomain", name="hoop", mat="rubber", type=kind)
    # Three axial constraints at the symmetry plane, three tangential constraints
    # at cardinal directions. All radial motion remains free.
    boundary = element(root, "Boundary")
    q = sectors // 4
    for axis, stations in (("x", (0, q, 2*q)), ("y", (0, 2*q)), ("z", (q,))):
        restrain(geometry, boundary, axis, [mesh.node_id(i, 1, 0) for i in stations])
    if omega == 0:
        # A nonzero static state makes the zero-speed regression meaningful.
        surface(geometry, "inside", mesh.inside)
        load = element(element(root, "Loads"), "surface_load", type="pressure", surface="inside")
        element(load, "pressure", 100.0)
    elif not ale:
        load = element(element(root, "Loads"), "body_load", type="centrifugal")
        element(load, "angular_speed", omega)
        element(load, "rotation_axis", (1, 0, 0))
        element(load, "rotation_center", (0, 0, 0))
    logger = element(element(root, "Output"), "logfile")
    element(logger, "node_data", list(range(1, len(mesh.nodes)+1)), data=NODAL, file="ring.txt")
    add_step(element(root, "Step"), 1, "STATIC", 1)
    solver = root.find("Step/step/Control/solver")
    solver.find("min_residual").text = "1e-16"
    if ale:
        solver.set("type", "tyre-steady-rolling")
        element(solver, "angular_speed", omega)
    return root, mesh


def solve(path, n, omega, exe, env, plugin):
    root, mesh = ring(n, omega, plugin is not None)
    console = run(path, root, exe, env, plugin)
    if plugin:
        for token in ("SOLVER_RESIDUAL", "DOMAIN_RESIDUAL", "DOMAIN_TANGENT"):
            require("TYRE_ALE_" + token in console, f"{path}: missing {token}")
        require(("TYRE_ALE_SPIN_ACTIVE" in console) == bool(omega), "Unexpected spin activation")
    _, state = records(path / "ring.txt", NODAL, len(mesh.nodes), 1)
    radial = [math.hypot(y+row[1], z+row[2]) - math.hypot(y, z)
              for (_, y, z), row in zip(mesh.nodes, state, strict=True)]
    averages = [sum(radial[i:i+6])/6 for i in range(0, len(radial), 6)]
    growth = math.fsum(averages)/n
    spread = max(averages) - min(averages)
    require(growth > 0 and spread < 1e-7, f"Unexpected ring distortion {growth}, {spread} m")
    expected = membrane_limit(omega)
    summary = dict(sectors=n, angular_speed_rad_s=omega, growth_m=growth, spread_m=spread,
                   linear_membrane_limit_m=expected if omega else None,
                   linear_deviation_percent=100*abs(growth/expected - 1) if expected else None)
    print(summary, flush=True)
    return summary, state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    exe, env = host(args.toolchain)
    plugin = args.plugin.resolve(strict=True)
    out = args.out.resolve()
    rows = []
    for n in SECTORS:
        native, a = solve(out/f"native-{n}", n, OMEGA, exe, env, None)
        ale, b = solve(out/f"ale-{n}", n, OMEGA, exe, env, plugin)
        diff = max(math.dist(x[:3], y[:3]) for x, y in zip(a, b, strict=True))
        rows.append(dict(native=native, ale=ale, max_position_difference_m=diff,
                         native_deviation_percent=100*diff/native["growth_m"]))
    reverse, negative = solve(out/"reverse", n, -OMEGA, exe, env, plugin)
    half, _ = solve(out/"half", n, OMEGA/2, exe, env, plugin)
    require(math.isclose(ale["growth_m"], 4*half["growth_m"], rel_tol=0.01),
            "Small-strain radial displacement must scale with angular speed squared")
    _, static = solve(out/"static", SECTORS[0], 0, exe, env, None)
    zero, at_rest = solve(out/"zero", SECTORS[0], 0, exe, env, plugin)
    rest_error = max(math.dist(x[:3], y[:3]) for x, y in zip(static, at_rest, strict=True))
    require(rest_error < 1e-10, "Zero-speed solution differs from loaded static reference")
    require(max(math.dist(x[:3], y[:3]) for x, y in zip(b, negative, strict=True)) < 1e-9,
            "Reversing the spin changed the frictionless ring")
    require(ale["linear_deviation_percent"] < 2 and native["linear_deviation_percent"] < 2,
            "Fine ring does not recover the small-strain membrane limit")
    require(rows[-1]["native_deviation_percent"] < 0.1, "Large difference from centrifugal reference")
    require(all(b["native_deviation_percent"] < a["native_deviation_percent"]/3
                for a, b in zip(rows, rows[1:])), "Mesh refinement does not recover the native result")
    report = dict(status="passed", comparisons=rows, reverse=reverse, half_speed=half,
                  pressurized_zero=zero, max_static_difference_m=rest_error,
                  plugin_sha256=sha256(plugin.read_bytes()).hexdigest())
    text = json.dumps(report, indent=2, allow_nan=False)
    (out / "report.json").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
