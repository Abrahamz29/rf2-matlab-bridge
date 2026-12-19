"""Verify the M3 solver on the layered tyre after the native FEBio steps."""

import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import sys

from check_laminate import host
from check_platform import CONFIG, HOST_VERSION, NORMAL, require


EXPORTER = Path(__file__).resolve().parents[1] / "build_spin.py"


def frame(path, wanted, width):
    rows = {}
    time = None
    with path.open() as stream:
        for line in stream:
            if line.startswith("*Time"):
                time = float(line.split("=")[1])
            elif time == wanted and line.strip() and not line.startswith("*"):
                number, *fields = line.split(",")
                index = int(number)
                values = tuple(map(float, fields))
                require(len(values) == width and all(map(math.isfinite, values)) and index not in rows,
                        f"Invalid frame at t={time} in {path}")
                rows[index] = values
    require(rows, f"No records for t={wanted} in {path}")
    return rows


def summary(case):
    manifest = json.loads((case / "mesh.json").read_text(encoding="utf-8"))
    text = (case / "console.txt").read_text(errors="replace")
    match = HOST_VERSION.search(text)
    require(match and match[1] == "4.13.0" and NORMAL.search(text), f"Incomplete spin run in {case}")
    end = manifest["spin_time"]
    markers = tuple(
        re.search(rf"\bTYRE_ALE_{key}\b", text)
        for key in ("SOLVER_RESIDUAL", "DOMAIN_RESIDUAL", "DOMAIN_TANGENT", "SPIN_ACTIVE")
    )
    require(all(markers[:3]), "The steady rotation solver or domain was bypassed")
    require(bool(markers[3]) == (manifest["angular_speed_rad_s"] != 0), "Incorrect activation of inertia")
    rates = [float(rate) for rate in re.findall(r"TYRE_ALE_INIT angular_speed=(\S+)", text)]
    require(len(rates) > 1 and math.isclose(rates[-1], manifest["angular_speed_rad_s"], abs_tol=1e-12),
            "The speed ramp did not reach its target")
    expected_nodes = set(range(1, len(manifest["nodes"]) + 1))
    beads = manifest["bead_start"] + manifest["bead_end"]
    outside = {index for face in manifest["exterior"] for index in face}
    loaded = manifest["spin_contact"] == "frictionless"
    states = []
    for time in (end - 1, end):
        nodes = frame(case / "nodes.csv", time, 6)
        require(nodes.keys() == expected_nodes, "Incomplete nodal field")
        for node in beads:
            require(math.dist(nodes[node][:3], manifest["nodes"][node - 1]) < 1e-10,
                    f"Bead {node} changed its mounted position")
        reaction = next(iter(frame(case / "forces.csv", time, 3).values()))
        area = next(iter(frame(case / "contact.csv", time, 1).values()))[0]
        radii = [math.hypot(*nodes[index][1:3]) for index in outside]
        require((area > 0 and reaction[2] > 0) if loaded else abs(area) + abs(reaction[2]) < 1e-8,
                "Unexpected normal contact state")
        require(math.hypot(*reaction[:2]) < 1e-6, "The frictionless road generated a shear force")
        # The closed rim boundaries have zero net vertical pressure area.
        # Integrated convective inertia also has zero net force on a closed sweep.
        bead_force = math.fsum(nodes[index][5] for index in beads)
        balance = abs(bead_force - reaction[2])
        require(balance < max(1e-3, 5e-4 * abs(reaction[2])), f"Vertical force imbalance {balance} N")
        states.append({"mean_exterior_radius_m": math.fsum(radii) / len(radii),
                       "Fz_N": reaction[2], "balance_error_N": balance, "contact_area_m2": area})
    change = states[1]["mean_exterior_radius_m"] - states[0]["mean_exterior_radius_m"]
    if manifest["angular_speed_rad_s"] == 0:
        require(abs(change) < 1e-9, f"Zero rotation changed the static radius by {change} m")
    else:
        require(change > 1e-7, f"Expected positive average radial expansion, obtained {change} m")
    return {
        "status": "passed", "angular_speed_rad_s": manifest["angular_speed_rad_s"],
        "spin_contact": manifest["spin_contact"], "before": states[0], "after": states[1],
        "mean_radial_change_m": change, "nodes": len(expected_nodes),
        "model_input_sha256": manifest["model_input_sha256"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--angular-speed", type=float, default=40.0)
    parser.add_argument("--footprint", action="store_true")
    args = parser.parse_args()
    exe, env = host(args.toolchain)
    plugin = args.plugin.resolve(strict=True)
    case = args.out.resolve()
    command = [sys.executable, "-B", EXPORTER, "--model", args.model.resolve(strict=True),
               "--out", case, "--angular-speed", str(args.angular_speed)]
    if args.footprint:
        command.append("--footprint")
    subprocess.run(command, check=True)
    (case / "config.xml").write_text(CONFIG, encoding="utf-8")
    with (case / "console.txt").open("xb") as stream:
        subprocess.run(
            [exe, "-config", "config.xml", "-i", "model.feb", "-import", plugin],
            cwd=case, env=env, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
            check=True, timeout=3600,
        )
    result = json.dumps(summary(case), indent=2, allow_nan=False)
    (case / "report.json").write_text(result + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    main()
