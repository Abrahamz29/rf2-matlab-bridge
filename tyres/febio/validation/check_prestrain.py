"""M2. Native FEBio checks of prestrained cords in synthetic rubber specimens (SI)."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

from check_laminate import host
from check_platform import DT, add_step, records, require, run

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_static import add_curve, add_material, element
from mesh import build_mesh


RUBBER = {"density_kg_m3": 1100, "bulk_pa": 1e9, "c1_pa": 5e5, "c2_pa": 0}
E, TOE = 1e8, 1.03
STRESS = "sx;sy;sz;sxy;sxz;syz"
NODAL = "ux;uy;uz;Rx;Ry;Rz"


def material(parent, prestrain, angle=0, *, ident=1, name="rubber", modulus=E):
    family = {"angle_deg": angle, "effective_modulus_pa": modulus,
              "toe_stretch": TOE, "toe_exponent": 2, "prestrain": prestrain}
    add_material(parent, ident, name, RUBBER, [family], {prestrain: ident})


def ramp(data, strain, ident=1):
    add_curve(data, ident, [(0, 1), (2 * DT, 1 + strain)])


def controls(root, *, residual_floor=1e-18):
    steps = element(root, "Step")
    add_step(steps, 1, "STATIC", 1)
    add_step(steps, 2, "STATIC", 2)
    for floor in steps.findall("step/Control/solver/min_residual"):
        floor.text = str(residual_floor)


def axes(data, domain, vectors):
    field = element(data, "ElementData", type="mat_axis", elem_set=domain)
    for lid, (a, d) in enumerate(vectors, 1):
        entry = element(field, "elem", lid=lid)
        element(entry, "a", a)
        element(entry, "d", d)


def cube(angle, strain, *, wrapped_zero=False, rotated=False):
    """Constrain x and y. One face is free in z, the other stays at z=10 mm."""
    root = ET.parse(Path(__file__).with_name("block.feb")).getroot()
    materials = root.find("Material")
    materials.clear()
    material(materials, strain, angle)
    if wrapped_zero:
        # A neutral wrapper must reproduce the bare law even under nonzero load.
        mixture = materials.find("material")
        law = mixture.find("solid[@type='fiber-pow-linear-uncoupled']")
        mixture.remove(law)
        law.tag = "elastic"
        wrapper = element(mixture, "solid", type="uncoupled prestrain elastic")
        wrapper.append(law)
        gradient = element(wrapper, "prestrain", type="in-situ stretch")
        element(gradient, "stretch", 1)
        element(gradient, "isochoric", 1)
    if rotated:
        data = ET.Element("MeshData")
        root.insert(list(root).index(root.find("Boundary")), data)
        axes(data, "block", [((0, 1, 0), (-1, 0, 0))])
    if strain:
        root.remove(root.find("Loads"))
        data = root.find("LoadData")
        data.clear()
        ramp(data, strain)
    root.find("Output/logfile/element_data").set("data", STRESS)
    controls(root)
    return root


def cube_result(path):
    nodes = records(path / "states.txt", "uz;vz;az;Rz", 8, 3)
    stress = records(path / "stress.txt", STRESS, 1, 3)
    return [(frame[0][0], *values[0]) for frame, values in zip(nodes, stress, strict=True)]


def check_cube(history, angle):
    """Check the stress difference independently in the beta=2 toe region.

    With F=diag(1,1,J), axial minus transverse Cauchy stress cancels
    the pressure and rubber. In-plane shear tests the signed cord angle.
    """
    a = math.radians(2 * angle)
    errors = []
    for frame, (uz, sx, sy, sz, sxy, sxz, syz) in enumerate(history):
        stretch = 1 + 0.01 * min(2, frame)
        jacobian = 1 - uz / 0.01
        invariant = stretch**2 * jacobian**(-2/3)
        require(1 <= invariant < TOE**2, "Cord outside the analytic toe region")
        amplitude = E * invariant * (invariant - 1) / (2 * TOE**3 * jacobian)
        actual = (sx - sy, 2 * sxy, sz, sxz, syz)
        target = (amplitude * math.cos(a), amplitude * math.sin(a), 0, 0, 0)
        errors.append(max(abs(x - y) for x, y in zip(actual, target)))
    require(max(errors) < 1.0, f"Unexpected cord stress at {angle} degrees: {errors} Pa")
    require(0 > history[1][0] > history[2][0] and
            math.isclose(history[2][0], history[3][0], rel_tol=1e-8), "Ramp or hold failed")
    return {"angle_deg": angle, "max_error_pa": max(errors),
            "stress_at_1pct_pa": history[1][1:], "stress_at_2pct_pa": history[2][1:]}


def restart_cube(path, exe, env, reference):
    deck = cube(0, 0.02)
    steps = deck.find("Step")
    last = steps[-1]
    steps.remove(last)
    run(path, deck, exe, env, dump=True)
    digest = sha256((path / "state.dmp").read_bytes()).hexdigest()
    restart = ET.Element("febio_restart", version="4.0")
    element(restart, "Archive", "state.dmp")
    element(restart, "Step").append(last)
    run(path, restart, exe, env)
    require(sha256((path / "state.dmp").read_bytes()).hexdigest() == digest,
            "Checkpoint was overwritten")
    for after, before in zip(cube_result(path), reference, strict=True):
        require(math.isclose(after[0], before[0], abs_tol=1e-12) and
                max(abs(a - b) for a, b in zip(after[1:], before[1:])) < 1e-3,
                "Resumed strain ramp differs from continuous solution")
    return digest


def restrain(mesh, boundary, axis, ids):
    # Prescribed zeros make the force on each supporting DOF visible in the log.
    name = "anchor_" + axis
    element(mesh, "NodeSet", ids, name=name)
    bc = element(boundary, "bc", type="prescribed displacement", node_set=name)
    element(bc, "dof", axis)
    element(bc, "value", 0)


def free_ring(path, exe, env):
    """A closed, thin hoop under uniform prestrain with six rigid modes removed."""
    strain = 0.0005
    m = build_mesh({
        "profile": [{"s": 0, "inner_m": [-0.005, 0.099], "outer_m": [-0.005, 0.101]},
                    {"s": 1, "inner_m": [0.005, 0.099], "outer_m": [0.005, 0.101]}],
        "layers": [{"name": "Hoop", "rubber": "rubber", "thickness_fraction": 1}],
        "mesh": {"sectors": 24, "profile_intervals": 2},
    })
    root = ET.Element("febio_spec", version="4.0")
    element(root, "Module", type="solid")
    material(element(root, "Material"), strain)
    mesh = element(root, "Mesh")
    nodes = element(mesh, "Nodes", name="ring")
    for i, point in enumerate(m.nodes, 1):
        element(nodes, "node", point, id=i)
    cells = element(mesh, "Elements", type="hex8", name="hoop")
    for cell in m.elements:
        element(cells, "elem", cell.nodes, id=cell.id)
    element(element(root, "MeshDomains"), "SolidDomain", name="hoop",
            mat="rubber", type="three-field-solid")
    axes(element(root, "MeshData"), "hoop", [(e.e_circ, e.e_meridian) for e in m.elements])
    boundary = element(root, "Boundary")
    for axis, sectors in (("x", (0, 6, 12)), ("y", (0, 12)), ("z", (6,))):
        restrain(mesh, boundary, axis, [m.node_id(i, 1, 0) for i in sectors])
    ramp(element(root, "LoadData"), strain)
    logger = element(element(root, "Output"), "logfile")
    element(logger, "node_data", list(range(1, len(m.nodes) + 1)), data=NODAL, file="ring.txt")
    # On a held configuration the relative criterion approaches machine noise.
    # Use an absolute floor for the squared nodal-force norm (1e-7 N).
    controls(root, residual_floor=1e-14)
    run(path, root, exe, env)
    history = records(path / "ring.txt", NODAL, len(m.nodes), 3)
    reaction = max(abs(f) for frame in history for row in frame for f in row[3:])
    require(reaction < 1e-5, f"Unbalanced free ring: {reaction} N")
    changes = []
    for frame in history:
        radial = [math.hypot(y + row[1], z + row[2]) - math.hypot(y, z)
                  for (_, y, z), row in zip(m.nodes, frame, strict=True)]
        mean = [sum(radial[i:i+6]) / 6 for i in range(0, len(radial), 6)]
        require(max(mean) - min(mean) < 1e-8, "Nonuniform radial change")
        changes.append(sum(mean) / len(mean))
    # Thin-membrane, linear incompressible limit. Rubber stiffness is 3G.
    cord = E / TOE**3
    predicted = -0.10 * strain * cord / (cord + 6 * RUBBER["c1_pa"])
    require(0 > changes[1] > changes[2] and math.isclose(changes[2], predicted, rel_tol=0.03)
            and math.isclose(changes[3], changes[2], abs_tol=1e-10),
            f"Hoop shrinkage {changes} vs membrane value {predicted} m")
    return {"mean_radius_change_m": changes, "thin_ring_linear_limit_m": predicted,
            "max_reaction_n": reaction, "relative_error_pct": 100 * abs(changes[2] / predicted - 1)}


def bonded_strip(path, exe, env):
    """Two equal, bonded plies. Different cord prestretches drive free bending.

    The plane-strain, incompressible linear limit has axial stiffness 4G
    in the rubber plus E/toe^3 in the cords. Both plies remain in tension
    in the cords. Zero section force and moment determine strain and curvature.
    """
    length, thickness = 0.024, 0.002
    average, offset = 1e-4, 2e-5
    nx, nz = 96, 8
    shear = 2 * RUBBER["c1_pa"]
    modulus = 4 * shear * TOE**3
    root = ET.Element("febio_spec", version="4.0")
    element(root, "Module", type="solid")
    materials = element(root, "Material")
    mesh = element(root, "Mesh")
    nodes = element(mesh, "Nodes", name="strip")
    domains = element(root, "MeshDomains")
    boundary = element(root, "Boundary")
    data = element(root, "LoadData")

    def node(i, j, k):
        return 1 + (2 * i + j) * (nz + 1) + k

    for i in range(nx + 1):
        for j in range(2):
            for k in range(nz + 1):
                position = (length * (i / nx - 0.5), 0.002 * j, thickness * (k / nz - 0.5))
                element(nodes, "node", position, id=node(i, j, k))
    for ident, prestrain in enumerate((average - offset, average + offset), 1):
        name = f"ply{ident}"
        material(materials, prestrain, ident=ident, name=name, modulus=modulus)
        ramp(data, prestrain, ident)
        group = element(mesh, "Elements", type="hex8", name=name)
        element(domains, "SolidDomain", name=name, mat=name, type="three-field-solid")
        for k in range((ident - 1) * (nz // 2), ident * (nz // 2)):
            for i in range(nx):
                face = (node(i, 0, k), node(i + 1, 0, k), node(i + 1, 1, k), node(i, 1, k))
                element(group, "elem", face + tuple(n + 1 for n in face), id=1 + k * nx + i)
    ids = list(range(1, len(nodes) + 1))
    restrain(mesh, boundary, "y", ids)
    restrain(mesh, boundary, "x", [node(nx//2, j, k) for j in range(2) for k in range(nz + 1)])
    restrain(mesh, boundary, "z", [node(nx//2, j, nz//2) for j in range(2)])
    logger = element(element(root, "Output"), "logfile")
    element(logger, "node_data", ids, data=NODAL, file="strip.txt")
    controls(root, residual_floor=1e-16)
    run(path, root, exe, env)
    frame = records(path / "strip.txt", NODAL, len(nodes), 3)[-1]
    # Measure away from both free-end boundary layers.
    x = length / 4
    left, right = (frame[node(i, 0, nz//2) - 1] for i in (nx//4, 3*nx//4))
    strain = (right[0] - left[0]) / (2 * x)
    curvature = -(left[2] + right[2]) / x**2
    ratio = (modulus / TOE**3) / (4 * shear + modulus / TOE**3)
    predicted_strain = -average * ratio
    predicted_curvature = -3 * offset * ratio / thickness
    require(math.isclose(strain, predicted_strain, rel_tol=0.01),
            f"Strip strain {strain} vs {predicted_strain}")
    require(math.isclose(curvature, predicted_curvature, rel_tol=0.03),
            f"Strip curvature {curvature} vs {predicted_curvature} /m")
    return {"strain": strain, "linear_strain": predicted_strain,
            "curvature_per_m": curvature, "linear_curvature_per_m": predicted_curvature,
            "curvature_error_pct": 100 * abs(curvature / predicted_curvature - 1)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        parser.error(f"Choose an empty output directory: {out}")
    exe, env = host(args.toolchain)
    report = {}
    for name, angle in (("x", 0), ("rotated", 90), ("bias", -45)):
        run(out / name, cube(0 if name == "rotated" else angle, 0.02,
                             rotated=name == "rotated"), exe, env)
        report[name] = check_cube(cube_result(out / name), angle)
    for name in ("bare", "neutral"):
        run(out / name, cube(0, 0, wrapped_zero=name == "neutral"), exe, env)
    base = cube_result(out / "bare")
    require(abs(base[-1][0]) > 1e-9, "Zero-prestrain reference has no deformation")
    for a, b in zip(base, cube_result(out / "neutral"), strict=True):
        require(math.isclose(a[0], b[0], abs_tol=1e-12) and
                max(abs(x - y) for x, y in zip(a[1:], b[1:])) < 1e-3, "Neutral wrapper mismatch")
    report["neutral_uz_m"] = base[-1][0]
    report["free_ring"] = free_ring(out / "ring", exe, env)
    report["bonded_strip"] = bonded_strip(out / "strip", exe, env)
    report["checkpoint_sha256"] = restart_cube(out / "checkpoint", exe, env, cube_result(out / "x"))
    report["status"] = "passed"
    text = json.dumps(report, indent=2, allow_nan=False)
    (out / "report.json").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
