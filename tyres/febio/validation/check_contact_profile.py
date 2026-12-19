"""M5. Close and reopen a flexible rolling ring, checking FEBio's matrix graph."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from check_laminate import host
from check_platform import DT, records, require, run
from check_rolling_contact import N, NODAL, fixture
from check_rolling_tangent import markers
from build_static import add_curve, element


def flexible_ring():
    root, ring = fixture(20, (0.03, 1.92), -0.0001)
    mesh = root.find("Mesh")
    boundary = root.find("Boundary")
    boundary.clear()
    # Leave all three DOFs of every outer node free. A sweep with prescribed
    # tread motion alone would not exercise the global contact matrix.
    inner = [ring.node_id(i, j, 0) for i in range(N) for j in (0, 1)]
    element(mesh, "NodeSet", inner, name="hub")
    for group, axes in (("hub", "xyz"), ("road_nodes", "xy")):
        bc = element(boundary, "bc", type="zero displacement", node_set=group)
        for axis in axes:
            element(bc, axis + "_dof", 1)
    bc = element(boundary, "bc", type="prescribed displacement", node_set="road_nodes")
    element(bc, "dof", "z")
    element(bc, "value", 0.0009, lc=1)
    curves = ET.Element("LoadData")
    root.insert(list(root).index(root.find("Output")), curves)
    add_curve(curves, 1, ((0, 0), (DT, 0), (4*DT, 1), (7*DT, 0), (8*DT, 0)))
    contact = root.find("Contact/contact")
    contact.find("penalty").text = "5e7"
    contact.find("tangential_penalty").text = "1e7"
    element(contact, "check_tangent", 1)
    root.find("Step/step/Control/time_steps").text = "8"
    return root, ring


def solve(path, exe, env, plugin):
    root, ring = flexible_ring()
    digest = sha256(plugin.read_bytes()).hexdigest()
    log = run(path, root, exe, env, plugin)
    require(sha256(plugin.read_bytes()).hexdigest() == digest, "DLL changed during test")
    nnz = list(map(int, re.findall(r"Nr of nonzeroes in stiffness matrix[.\s]+:\s*(\d+)", log)))
    require(nnz, "Missing FEBio matrix sizes")
    steps = {round(row["time"]/DT): row for row in markers(log, "CONTACT_RESIDUAL")}
    require(sorted(steps) == list(range(1, 9)), "Incomplete loading cycle")
    require(steps[1]["area0"] == steps[8]["area0"] == 0 and
            0 < steps[2]["area0"] < steps[4]["area0"], "Expected opening and changing footprint")
    require(steps[2]["stick"] > 0 and steps[2]["slip"] > 0, "Missing mixed friction state")
    for i in (2, 3):
        require(math.isclose(steps[i]["Fz"], steps[8-i]["Fz"], rel_tol=1e-7),
                "The steady solution changed after unloading to the same height")
    checks = markers(log, "TANGENT_CHECK")
    require(all(row["same_counts"] == 1 for row in checks), "Nonsmooth finite difference")
    errors = [row[key] for row in checks for key in ("normal_relative", "shear_relative")]
    require(all(0 <= error < 1e-6 for error in errors), "Incorrect tangent on deforming surface")
    history = records(path / "ring.txt", NODAL, len(ring.nodes), 8)
    require(max(math.dist(a[:3], b[:3]) for a, b in zip(history[1], history[8])) < 1e-10,
            "The ring did not recover its unloaded shape")
    return dict(plugin_sha256=digest, nnz=nnz, max_tangent_relative=max(errors),
                contact=list(steps.values())), history


def compare(result, history, reference, previous):
    require(set(reference["nnz"]) == {result["full_strip_nnz"]}, "Expected full-strip reference")
    errors = {}
    for key in ("Fx", "Fy", "Fz", "Mx", "My", "Mz"):
        peak = max(abs(row[key]) for row in reference["contact"])
        require(peak > 1e-6, f"Insufficient reference signal for {key}")
        delta = max(abs(a[key]-b[key]) for a, b in zip(result["contact"], reference["contact"], strict=True))
        errors[key] = 100 * delta / peak
        require(errors[key] < 1e-5, f"Changed {key} by {errors[key]}% of peak")
    shift = max(math.dist(a[:3], b[:3]) for old, new in zip(previous, history, strict=True)
                for a, b in zip(old, new, strict=True))
    require(shift < 1e-10, "Contact profile changed displacements")
    return dict(plugin_sha256=reference["plugin_sha256"], max_error_pct_of_peak=errors,
                max_displacement_difference_m=shift)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    parser.add_argument("--full-strip-plugin", type=Path, help="Optional earlier DLL for a direct comparison")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    exe, env = host(args.toolchain)
    result, history = solve(args.out, exe, env, args.plugin.resolve(strict=True))
    # Each free sector edge has two 3-DOF nodes. HEX8 assembly connects each
    # edge to itself and its two neighbours. The plate contributes 8 z DOFs.
    opened = 6*N * 18 + 8**2
    dense_strip = (6*N)**2 + 8**2
    nnz = result["nnz"]
    require(nnz[0] == nnz[-1] == min(nnz) == opened, "Unexpected open-contact profile")
    require(opened < max(nnz) < dense_strip/4, "Expected local upstream couplings")
    result.update(status="passed", full_strip_nnz=dense_strip,
                  peak_nnz_reduction_pct=100*(1-max(nnz)/dense_strip))
    if args.full_strip_plugin:
        reference, previous = solve(args.out / "full-strip", exe, env, args.full_strip_plugin.resolve(strict=True))
        result["comparison"] = compare(result, history, reference, previous)
    (args.out / "report.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(f"Passed flexible contact cycle, {min(nnz)} to {max(nnz)} matrix entries")


if __name__ == "__main__":
    main()
