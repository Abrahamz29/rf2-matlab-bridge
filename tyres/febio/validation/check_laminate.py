"""M1. Check ply ordering on a bonded, laterally constrained FEBio coupon."""
import argparse
from collections import defaultdict
import json
import math
import os
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from check_platform import DT, add_step, records, require, run


WIDTH, LENGTH, PLY = 0.008, 0.04, 0.001  # m
MODULI = {"soft": 1e6, "hard": 1e8}  # Pa
NU = 0.3
EPSILON = 1e-5
CURVATURE = EPSILON / (2 * PLY)


def host(toolchain):
    build = toolchain.resolve(strict=True) / "native-build"
    exe = (build / "bin/febio4.exe").resolve(strict=True)
    cache = (build / "CMakeCache.txt").read_text(encoding="utf-8")
    compiler = re.search(r"^CMAKE_CXX_COMPILER:[^=]+=(.+)$", cache, re.M)
    require(compiler, f"Missing CMAKE_CXX_COMPILER in {build}")
    mingw = Path(compiler[1].strip()).parent
    env = dict(os.environ, OMP_NUM_THREADS="1", OMP_DYNAMIC="FALSE", OPENBLAS_NUM_THREADS="1")
    env["PATH"] = os.pathsep.join([str(mingw), str(exe.parent), env["PATH"]])
    return exe, env


def reference(layers):
    """Small-strain solution at epsilon_yy = epsilon_zz = 0, symmetric layups."""
    extension, bending = 0.0, 0.0
    for i, material in enumerate(layers):
        axial_modulus = MODULI[material] * (1 - NU) / ((1 + NU) * (1 - 2*NU))
        low, high = (i - 2) * PLY, (i - 1) * PLY
        extension += WIDTH * axial_modulus * (high - low)
        bending += WIDTH * axial_modulus * (high**3 - low**3) / 3
    return extension, bending


def coupon(layers):
    """Use one quadratic HEX20 per ply with shared interface nodes.

    At both end sections prescribe u_x = x*(epsilon + curvature*z).
    Constrain u_y = 0 and u_z = -curvature*x^2/2 on all nodes. This
    leaves interior u_x free and cancels linear xz shear exactly.
    """
    root = ET.Element("febio_spec", version="4.0")
    ET.SubElement(root, "Module", type="solid")
    materials = ET.SubElement(root, "Material")
    for mid, (name, modulus) in enumerate(MODULI.items(), 1):
        material = ET.SubElement(materials, "material", type="neo-Hookean", id=str(mid), name=name)
        ET.SubElement(material, "E").text = str(modulus)
        ET.SubElement(material, "v").text = str(NU)
    mesh = ET.SubElement(root, "Mesh")
    nodes = ET.SubElement(mesh, "Nodes", name="coupon")
    domains = ET.SubElement(root, "MeshDomains")
    coordinates = {}
    ring = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    midpoints = [(0, -1), (1, 0), (0, 1), (-1, 0)]
    for i, name in enumerate(layers):
        layer = f"ply{i}"
        elements = ET.SubElement(mesh, "Elements", name=layer, type="hex20")
        ET.SubElement(domains, "SolidDomain", name=layer, mat=name)
        ids = []
        for offset, corners in ((0, ring), (1, ring), (0, midpoints), (1, midpoints), (0.5, ring)):
            for x, y in corners:
                pt = (x*LENGTH/2, y*WIDTH/2, (i - 2 + offset)*PLY)
                ids.append(coordinates.setdefault(pt, len(coordinates) + 1))
        ET.SubElement(elements, "elem", id=str(i+1)).text = ",".join(map(str, ids))

    displacements = defaultdict(list)
    for (x, y, z), index in coordinates.items():
        ET.SubElement(nodes, "node", id=str(index)).text = f"{x},{y},{z}"
        displacements["y", 0.0, 0.0].append(index)
        displacements["z", 0.0, -0.5*CURVATURE*x*x].append(index)
        if x != 0:
            displacements["x", EPSILON*x, CURVATURE*z*x].append(index)

    boundary = ET.SubElement(root, "Boundary")
    curves = ET.SubElement(root, "LoadData")
    for number, ((axis, stretch, bend), ids) in enumerate(displacements.items(), 1):
        field = f"field{number}"
        ET.SubElement(mesh, "NodeSet", name=field).text = ",".join(map(str, ids))
        bc = ET.SubElement(boundary, "bc", type="prescribed displacement", node_set=field)
        ET.SubElement(bc, "dof").text = axis
        ET.SubElement(bc, "value", lc=str(number)).text = "1"
        controller = ET.SubElement(curves, "load_controller", id=str(number), type="loadcurve")
        points = ET.SubElement(controller, "points")
        for i, value in enumerate((0, stretch, bend)):
            ET.SubElement(points, "pt").text = f"{i*DT},{value}"
    logger = ET.SubElement(ET.SubElement(root, "Output"), "logfile")
    record = ET.SubElement(logger, "node_data", data="Rx", file="reactions.txt")
    record.text = ",".join(map(str, coordinates.values()))
    add_step(ET.SubElement(root, "Step"), 1, "STATIC", 2)
    return root, coordinates


def solve(path, layers, exe, env):
    deck, nodes = coupon(layers)
    run(path, deck, exe, env)
    _, stretch, bend = records(path / "reactions.txt", "Rx", len(nodes), 2)
    # FEBio reports the load exerted on the prescribed end fixture.
    right = [(index-1, z) for (x, _, z), index in nodes.items() if x > 0]
    extension = -sum(stretch[i][0] for i, _ in right) / EPSILON
    bending = -sum(bend[i][0]*z for i, z in right) / CURVATURE
    exact_a, exact_d = reference(layers)
    for actual, expected in ((extension, exact_a), (bending, exact_d)):
        require(math.isclose(actual, expected, rel_tol=1e-4), f"{path}: {actual} vs {expected}")
    return dict(layers=layers, extension_N=extension, exact_extension_N=exact_a,
                bending_Nm2=bending, exact_bending_Nm2=exact_d)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    exe, env = host(args.toolchain)
    outer = solve(args.out / "outer", ("hard", "soft", "soft", "hard"), exe, env)
    inner = solve(args.out / "inner", ("soft", "hard", "hard", "soft"), exe, env)
    require(math.isclose(outer["extension_N"], inner["extension_N"], rel_tol=1e-4)
            and outer["bending_Nm2"] > inner["bending_Nm2"], "Unexpected effect of ply placement")
    report = dict(outer=outer, inner=inner, status="passed",
                  bending_ratio=outer["bending_Nm2"] / inner["bending_Nm2"])
    text = json.dumps(report, indent=2, allow_nan=False)
    (args.out / "report.json").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
