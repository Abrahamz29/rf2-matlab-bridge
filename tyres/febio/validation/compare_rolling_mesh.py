"""Compare matched rolling points on two meshes in the same road frame."""

import argparse
import json
import math
from pathlib import Path


def load_case(folder):
    manifest = json.loads((folder / "mesh.json").read_text())
    report_path = folder / "report.json"
    if report_path.exists():
        report = json.loads(report_path.read_text())
        return manifest, report["result"] if "result" in report else report
    parent_data = json.loads((folder.parent / "report.json").read_text())
    report = parent_data["result"]
    if report["case"] != folder.name:
        raise ValueError(f"{folder} was not the selected result")
    return manifest, report


def compare(coarse_directory, fine_directory):
    coarse, result_a = load_case(coarse_directory)
    fine, result_b = load_case(fine_directory)
    if coarse["operating_point"] != fine["operating_point"] or coarse["camber_deg"] != fine["camber_deg"]:
        raise ValueError("Both runs need identical load, pressure, temperature and camber inputs")
    mesh_a = coarse.get("mesh_settings", coarse["mesh_profile"])
    mesh_b = fine.get("mesh_settings", fine["mesh_profile"])
    axes = ("angles", "stations", "fractions")
    same_grid = all(coarse[key] == fine[key] for key in axes)
    if coarse["name"] != fine["name"] or same_grid:
        raise ValueError("Use two distinct meshes for the same construction")
    law_a, law_b = map(dict, (coarse["rolling_contact"], fine["rolling_contact"]))
    speed_a, speed_b = law_a.pop("road_velocity_m_s"), law_b.pop("road_velocity_m_s")
    speed_difference = math.dist(speed_a, speed_b)
    if law_a != law_b or speed_difference > 1e-6 or abs(coarse["angular_speed_rad_s"] - fine["angular_speed_rad_s"]) > 1e-6:
        raise ValueError("The speed and contact law inputs differ between the runs")

    components = {}
    a, b = result_a["road_frame"], result_b["road_frame"]
    for key in ("Fx", "Fy", "Fz", "Mx", "My", "Mz"):
        absolute = abs(a[key] - b[key])
        force = key.startswith("F")
        # Near zero use absolute tolerances and omit percentages.
        threshold = 1.0 if force else 0.05
        percent = None if abs(b[key]) < threshold else 100 * absolute / abs(b[key])
        accepted = absolute <= threshold if percent is None else percent <= (3 if force else 5)
        components[key] = {"coarser": a[key], "finer": b[key], "absolute_difference": absolute,
                           "difference_percent": percent, "within_development_target": accepted}
    return {
        "status": "passed" if all(row["within_development_target"] for row in components.values()) else "needs_refinement",
        "coarser_mesh": mesh_a, "finer_mesh": mesh_b,
        "road_speed_input_difference_m_s": speed_difference, "components": components,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coarse", required=True, type=Path)
    parser.add_argument("--fine", required=True, type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = compare(args.coarse, args.fine)
    encoded = json.dumps(result, indent=2, allow_nan=False)
    if args.report:
        args.report.write_text(encoded + "\n", encoding="utf-8")
    print(encoded)
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
