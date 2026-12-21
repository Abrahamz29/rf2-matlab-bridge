"""Compare matched rolling points or handling curves on two meshes."""

import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path


COMPONENTS = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
MESH_AXES = {"angular": "angles", "profile": "stations", "thickness": "fractions"}
CONTACT_AXES = {"contact": "angular", "contact-profile": "profile"}
CASE_IDENTITY_KEYS = ("model_input_sha256", "plugin_sha256")
BATCH_INPUT_KEYS = ("model_input_sha256", "scenario_sha256", "plugin_sha256")


def load_case(folder):
    manifest = json.loads((folder / "mesh.json").read_text())
    report_path = folder / "report.json"
    if report_path.exists():
        data = json.loads(report_path.read_text())
        report = data.get("result", data)
    else:
        data = json.loads((folder.parent / "report.json").read_text())
        report = data["result"]
        if report["case"] != folder.name:
            raise ValueError(f"{folder} was not the selected result")
    for key in CASE_IDENTITY_KEYS:
        if value := data.get(key):
            if manifest.setdefault(key, value) != value:
                raise ValueError(f"{folder} has different {key} values in its mesh and solver report")
    return manifest, report


def matched_pair(coarse_directory, fine_directory, axis=None, vertical_load=None, *, include_identity=False):
    coarse, result_a = load_case(coarse_directory)
    fine, result_b = load_case(fine_directory)
    op_a, op_b = dict(coarse["operating_point"]), dict(fine["operating_point"])
    if vertical_load is not None:
        op_a.pop("plate_travel_m")
        op_b.pop("plate_travel_m")
    if op_a != op_b or coarse["camber_deg"] != fine["camber_deg"]:
        raise ValueError("Both runs need identical operating inputs, including camber")
    mesh_a = coarse.get("mesh_settings", coarse["mesh_profile"])
    mesh_b = fine.get("mesh_settings", fine["mesh_profile"])
    changed = [name for name, key in MESH_AXES.items() if coarse[key] != fine[key]]
    if any(len(coarse[MESH_AXES[name]]) >= len(fine[MESH_AXES[name]]) for name in changed):
        raise ValueError("The fine run needs more samples on each changed mesh axis")
    law_a, law_b = map(dict, (coarse["rolling_contact"], fine["rolling_contact"]))
    speed_a, speed_b = law_a.pop("road_velocity_m_s"), law_b.pop("road_velocity_m_s")
    integration = {}
    for kind, direction in CONTACT_AXES.items():
        parameter = f"{direction}_subdivisions"
        coarser, finer = law_a.pop(parameter, 1), law_b.pop(parameter, 1)
        if coarser != finer:
            if coarser > finer:
                raise ValueError(f"The fine run needs more contact integration points in the {direction} direction")
            changed.append(kind)
        integration[f"{direction}_contact_subdivisions"] = {"coarser": coarser, "finer": finer}
    if coarse["name"] != fine["name"] or not changed:
        raise ValueError("Use two discretizations of the same construction")
    if axis is not None and changed != [axis]:
        raise ValueError(f"Expected only the {axis} mesh axis to change, found {', '.join(changed)}")
    speed_difference = math.dist(speed_a, speed_b)
    if law_a != law_b or speed_difference > 1e-6 or abs(coarse["angular_speed_rad_s"] - fine["angular_speed_rad_s"]) > 1e-6:
        raise ValueError("The speed and contact law inputs differ between the runs")
    wrenches = result_a["road_frame"], result_b["road_frame"]
    if not all(math.isfinite(wrench[key]) for wrench in wrenches for key in COMPONENTS):
        raise ValueError("Both cases need finite road-frame forces and moments")
    metadata = {
        "model": coarse["name"], "coarser_mesh": mesh_a, "finer_mesh": mesh_b, "changed_axes": changed,
        **integration,
        "road_speed_input_difference_m_s": speed_difference,
    }
    if include_identity:
        metadata.update({key: coarse[key] for key in CASE_IDENTITY_KEYS
                         if coarse.get(key) and coarse.get(key) == fine.get(key)})
    if vertical_load is not None:
        if not math.isfinite(vertical_load) or vertical_load <= 0:
            raise ValueError("The target normal load must be finite and positive")
        if any(abs(wrench["Fz"] - vertical_load) > 0.005 * vertical_load for wrench in wrenches):
            raise ValueError("Both cases must reach the target normal load within 0.5 percent")
        metadata["vertical_load_target_n"] = vertical_load
    return *wrenches, metadata


def deviation(component, absolute, peak_reference):
    force = component.startswith("F")
    threshold = 1.0 if force else 0.05
    percent = None if peak_reference < threshold else 100 * absolute / peak_reference
    accepted = absolute <= threshold if percent is None else percent <= (3 if force else 5)
    return {"absolute_difference": absolute, "difference_percent": percent, "within_development_target": accepted}


def compare(coarse_directory, fine_directory, axis=None, vertical_load=None):
    a, b, meshes = matched_pair(coarse_directory, fine_directory, axis, vertical_load, include_identity=True)
    components = {
        key: {"coarser": a[key], "finer": b[key], **deviation(key, abs(a[key] - b[key]), abs(b[key]))}
        for key in COMPONENTS
    }
    return {
        "status": "passed" if all(row["within_development_target"] for row in components.values()) else "needs_refinement",
        **meshes, "components": components,
    }


def batch_inputs(folder):
    report = json.loads((folder / "report.json").read_text())
    with (folder / "handling.csv").open(newline="", encoding="utf-8") as stream:
        names = [row["name"] for row in csv.DictReader(stream)]
    if report["status"] != "passed" or not names or len(names) != len(set(names)) or len(names) != report["completed"]:
        raise ValueError(f"{folder} must contain a complete handling run")
    curves = report.get("curves", dict.fromkeys(names, "handling"))
    if set(curves) != set(names):
        raise ValueError(f"{folder} does not have a curve assignment for each point")
    fingerprints = tuple(report[key] for key in BATCH_INPUT_KEYS)
    return fingerprints, curves


def batch_fingerprint(folder):
    report = (folder / "report.json").read_bytes()
    handling = (folder / "handling.csv").read_bytes()
    return sha256(report + b"\x00" + handling).hexdigest()


def compare_batches(coarse_directory, fine_directory, axis=None):
    coarse, curves = batch_inputs(coarse_directory)
    fine, fine_curves = batch_inputs(fine_directory)
    if coarse != fine or curves != fine_curves:
        raise ValueError("Both batches need the same tyre, scenario, and solver plugin")
    by_curve = {}
    mesh_pair = None
    maximum_speed_difference = 0.0
    for name, curve in curves.items():
        a, b, meshes = matched_pair(coarse_directory / name, fine_directory / name, axis)
        maximum_speed_difference = max(maximum_speed_difference, meshes.pop("road_speed_input_difference_m_s"))
        if mesh_pair is not None and mesh_pair != meshes:
            raise ValueError("Compare the same pair of mesh settings across the handling batches")
        mesh_pair = meshes
        by_curve.setdefault(curve, []).append((name, a, b))

    summaries = {}
    for curve, points in by_curve.items():
        components = {}
        for key in COMPONENTS:
            differences = [(abs(a[key] - b[key]), name) for name, a, b in points]
            worst, point = max(differences)
            peak = max(abs(b[key]) for _, _, b in points)
            components[key] = {"worst_point": point, "peak_reference": peak, **deviation(key, worst, peak)}
        summaries[curve] = {"points": len(points), "components": components}
    passed = all(row["within_development_target"] for curve in summaries.values() for row in curve["components"].values())
    return {"status": "passed" if passed else "needs_refinement", **mesh_pair,
            "road_speed_input_difference_m_s": maximum_speed_difference, "curves": summaries,
            "finer_batch_sha256": batch_fingerprint(fine_directory)}


def inspect_batch_progress(coarse_directory, fine_directory, axis):
    """Detect failures using a complete fine batch and individually finished coarse cases."""
    if axis not in MESH_AXES:
        raise ValueError("Progress inspection requires one mesh refinement axis")
    fine_inputs, curves = batch_inputs(fine_directory)
    coarse_request, fine_request = (json.loads((folder / "handling-request.json").read_text(encoding="utf-8"))
                                    for folder in (coarse_directory, fine_directory))
    for request in (coarse_request, fine_request):
        request.pop("mesh_overrides")
    if coarse_request != fine_request or tuple(fine_request[key] for key in BATCH_INPUT_KEYS) != fine_inputs:
        raise ValueError("Progress inspection needs the same scenario, tyre and solver request on both grids")

    peaks = {curve: dict.fromkeys(COMPONENTS, 0.0) for curve in curves.values()}
    for name, curve in curves.items():
        _, fine = load_case(fine_directory / name)
        for key in COMPONENTS:
            value = fine["road_frame"][key]
            if not math.isfinite(value):
                raise ValueError(f"{name} contains a nonfinite fine reference component {key}")
            peaks[curve][key] = max(peaks[curve][key], abs(value))

    compared = []
    breaches = []
    mesh_pair = None
    for name, curve in curves.items():
        case = coarse_directory / name
        if not (case / "report.json").is_file():
            continue
        coarse, fine, meshes = matched_pair(case, fine_directory / name, axis)
        meshes.pop("road_speed_input_difference_m_s")
        if mesh_pair is not None and mesh_pair != meshes:
            raise ValueError("Compare the same pair of mesh settings across the handling batches")
        mesh_pair = meshes
        compared.append(name)
        for key, peak in peaks[curve].items():
            error = deviation(key, abs(coarse[key] - fine[key]), peak)
            if not error["within_development_target"]:
                breaches.append({"curve": curve, "point": name, "component": key, "peak_reference": peak, **error})

    return {"status": "needs_refinement" if breaches else "pending", "axis": axis,
            "compared_points": compared, "expected_points": len(curves), "breaches": breaches,
            "finer_batch_sha256": batch_fingerprint(fine_directory)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--coarse", required=True, type=Path)
    parser.add_argument("--fine", required=True, type=Path)
    parser.add_argument("--axis", choices=(*MESH_AXES, *CONTACT_AXES), help="Require an isolated refinement of this axis")
    parser.add_argument("--vertical-load", type=float, help="Match measured normal loads near this target in N")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--batch", action="store_true", help="Compare all matched points from run_handling.py by curve")
    mode.add_argument("--batch-progress", action="store_true",
                      help="Report definite failures from finished coarse cases against a complete fine batch")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if (args.batch or args.batch_progress) and args.vertical_load is not None:
        parser.error("--vertical-load requires a single pair of runs")
    if args.batch_progress:
        if args.axis not in MESH_AXES:
            parser.error("--batch-progress needs --axis angular, profile or thickness")
        result = inspect_batch_progress(args.coarse, args.fine, args.axis)
    elif args.batch:
        result = compare_batches(args.coarse, args.fine, args.axis)
    else:
        result = compare(args.coarse, args.fine, args.axis, args.vertical_load)
    encoded = json.dumps(result, indent=2, allow_nan=False)
    if args.report:
        args.report.write_text(encoded + "\n", encoding="utf-8")
    print(encoded)
    if result["status"] != ("pending" if args.batch_progress else "passed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
