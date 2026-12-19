"""Verify directional response and balance in the synthetic M5 handling cases."""

import argparse
import csv
import json
import math
from pathlib import Path


EXPECTED = {"straight", "traction", "braking", "left", "right", "combined", "positive-camber", "negative-camber"}


def verify(case_directory, mu):
    with (case_directory / "handling.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    cases = {row["name"]: {key: float(value) for key, value in row.items() if key != "name"} for row in rows}
    if len(rows) != len(EXPECTED) or set(cases) != EXPECTED:
        raise ValueError(f"{case_directory} requires all {len(EXPECTED)} distinct handling cases")
    for name, row in cases.items():
        if not all(map(math.isfinite, row.values())):
            raise ValueError(f"Non-finite handling response in {name}")
        if row["Fz"] <= 0 or row["dissipation_w"] < 0:
            raise ValueError(f"Invalid load or dissipated power in {name}")
        if math.hypot(row["Fx"], row["Fy"]) > mu * row["Fz"] * 1.000001:
            raise ValueError(f"Integrated shear exceeds the Coulomb bound in {name}")
        if row["force_balance_error_n"] > 5e-4 * row["Fz"] or row["moment_balance_error_nm"] > 0.1:
            raise ValueError(f"Force or moment balance failed in {name}")
    base = cases["straight"]
    if abs(base["axle_torque_nm"]) > 0.1:
        raise ValueError("The reference rolling radius does not match the straight free-rolling case")
    if not cases["braking"]["Fx"] < base["Fx"] < cases["traction"]["Fx"]:
        raise ValueError("Braking and traction did not produce the expected longitudinal ordering")
    if not cases["right"]["Fy"] < base["Fy"] < cases["left"]["Fy"]:
        raise ValueError("The lateral slip signs did not produce the expected force ordering")
    combined = cases["combined"]
    if not (combined["Fx"] < base["Fx"] and combined["Fy"] > base["Fy"]):
        raise ValueError("Combined slip did not produce both expected force changes")
    if abs(cases["positive-camber"]["Fy"] - cases["negative-camber"]["Fy"]) < 1:
        raise ValueError("No measurable change in lateral force between the two camber directions")
    return {
        "status": "passed",
        "mesh_profile": json.loads((case_directory / "report.json").read_text())["mesh_profile"],
        "cases": len(cases),
        "longitudinal_slope_n_per_slip": (cases["traction"]["Fx"] - cases["braking"]["Fx"])/0.02,
        "lateral_slope_n_per_rad": (cases["left"]["Fy"] - cases["right"]["Fy"])/math.radians(2),
        "aligning_moment_slope_nm_per_rad": (cases["left"]["Mz"] - cases["right"]["Mz"])/math.radians(2),
        "straight_axle_torque_nm": base["axle_torque_nm"],
        "camber_force_delta_n": cases["positive-camber"]["Fy"] - cases["negative-camber"]["Fy"],
        "max_force_balance_error_n": max(row["force_balance_error_n"] for row in cases.values()),
        "max_moment_balance_error_nm": max(row["moment_balance_error_nm"] for row in cases.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_directory", type=Path)
    parser.add_argument("--mu", type=float, default=0.9)
    args = parser.parse_args()
    report = json.dumps(verify(args.case_directory, args.mu), indent=2, allow_nan=False)
    (args.case_directory / "verified-report.json").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
