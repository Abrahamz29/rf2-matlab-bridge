"""Check the numerical M5 evidence before starting the next milestone."""

import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path

from compare_rolling_mesh import CASE_IDENTITY_KEYS, CONTACT_AXES, COMPONENTS, batch_fingerprint, batch_inputs


M5_SCENARIO = Path(__file__).resolve().parents[2] / "scenarios/febio/synthetic_handling_sweep.json"


def read_report(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def m5_scenario_identity():
    scenario_bytes = M5_SCENARIO.read_bytes()
    scenario = json.loads(scenario_bytes)
    default_curve = scenario.get("defaults", {}).get("curve", "handling")
    curves = {point["name"]: point.get("curve", default_curve) for point in scenario["points"]}
    return sha256(scenario_bytes).hexdigest(), curves


def handling_coverage(folder):
    path = folder / "handling.csv"
    if not path.is_file():
        return {}
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    inputs = ("slip_ratio", "slip_angle_deg", "camber_deg", "plate_travel_m", "Fz", "gauge_pressure_pa", "speed_m_s")
    values = {key: [float(row[key]) for row in rows] for key in inputs}
    if not rows or not all(math.isfinite(value) for column in values.values() for value in column):
        raise ValueError(f"{path} requires finite handling data")
    return {
        "longitudinal_both_signs": min(values["slip_ratio"]) < 0 < max(values["slip_ratio"]),
        "lateral_both_signs": min(values["slip_angle_deg"]) < 0 < max(values["slip_angle_deg"]),
        "camber_both_signs": min(values["camber_deg"]) < 0 < max(values["camber_deg"]),
        "combined_slip": any(kappa != 0 and alpha != 0 for kappa, alpha in
                             zip(values["slip_ratio"], values["slip_angle_deg"], strict=True)),
        "multiple_loads": len(set(values["plate_travel_m"])) > 1 and len(set(values["Fz"])) > 1,
        "multiple_pressures": len(set(values["gauge_pressure_pa"])) > 1,
        "multiple_speeds": len(set(values["speed_m_s"])) > 1,
    }


def verify_tyre(folder, studies, expected_scenario=None):
    batch = read_report(folder / "report.json")
    model = batch.get("model")
    coverage = {}
    fingerprint = None
    scenario_matches = False
    if batch.get("status") == "passed" and (folder / "handling.csv").is_file():
        _, curves = batch_inputs(folder)
        if expected_scenario is None:
            expected_scenario = m5_scenario_identity()
        scenario_matches = (batch["scenario_sha256"], curves) == expected_scenario
        coverage = handling_coverage(folder)
        fingerprint = batch_fingerprint(folder)
    passed = [study for study in studies if study.get("status") == "passed" and study.get("model") == model]
    settings = {axis: set() for axis in ("angular", "profile", "contact", "contact-profile")}
    for study in passed:
        for axis, configurations in settings.items():
            if study["changed_axes"] != [axis]:
                continue
            if axis in ("angular", "profile") and (not fingerprint or study.get("finer_batch_sha256") != fingerprint):
                continue
            if axis in CONTACT_AXES and not all(batch.get(key) and batch[key] == study.get(key)
                                               for key in CASE_IDENTITY_KEYS):
                continue
            configurations.add((study["angular_contact_subdivisions"]["finer"],
                                study.get("profile_contact_subdivisions", {}).get("finer", 1)))
    common = settings["angular"] & settings["profile"] & settings["contact"]
    shared = {rule for rule in common if rule[1] == 1 or rule in settings["contact-profile"]}

    def describe(rules):
        return [{"angular": angular, "profile": profile} for angular, profile in sorted(rules)]

    return {
        "model": model, "model_input_sha256": batch.get("model_input_sha256"),
        "handling_batch": str(folder), "scenario_matches": scenario_matches, "coverage": coverage,
        "qualified_contact_settings_by_axis": {axis: describe(values) for axis, values in settings.items()},
        "qualified_common_contact_settings": describe(shared),
        "passed": bool(model and scenario_matches and coverage and all(coverage.values()) and shared),
    }


def verify_native(path):
    report = read_report(path)

    def accepted(components):
        return components.keys() == set(COMPONENTS) and all(value.get("passes") is True for value in components.values())

    settled_agreement = (report.get("status") == "passed" and accepted(report.get("ale_vs_native", {}))
                         and accepted(report.get("ale_vs_native_pointwise", {})))
    time, mesh = (report.get(f"{kind}_refinement", {}) for kind in ("time", "mesh"))
    time_passed = (time.get("status") == "passed" and accepted(time.get("deviations", {}))
                   and accepted(time.get("pointwise_deviations", {})))
    mesh_passed = (mesh.get("status") == "passed" and accepted(mesh.get("deviations", {}))
                   and accepted(mesh.get("pointwise_deviations", {})))
    native_input = report.get("model_input_sha256")
    ale_input = report.get("ale_model_input_sha256")
    return {"report": str(path), "model": report.get("model"),
            "model_input_sha256": native_input if native_input == ale_input else None,
            "ale_agreement": settled_agreement,
            "time_refinement": time_passed, "mesh_refinement": mesh_passed,
            "passed": settled_agreement and time_passed and mesh_passed}


def verify(manifest_path):
    manifest = read_report(manifest_path)
    base = manifest_path.parent
    expected_scenario = m5_scenario_identity()
    tyres = [verify_tyre(base / entry["handling"], [read_report(base / path) for path in entry["mesh"]], expected_scenario)
             for entry in manifest["tyres"]]
    native = [verify_native(base / path) for path in manifest["native"]]
    verified_models = {(tyre["model"], tyre["model_input_sha256"]) for tyre in tyres
                       if tyre["passed"] and tyre["model_input_sha256"]}
    verified_constructions = len({digest for _, digest in verified_models})
    native_passed = any(ref["passed"] and (ref["model"], ref["model_input_sha256"]) in verified_models
                        for ref in native)
    passed = verified_constructions >= 2 and native_passed
    return {"status": "passed" if passed else "needs_evidence", "verified_constructions": verified_constructions,
            "tyres": tyres, "native": native}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = verify(args.manifest.resolve(strict=True))
    content = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.report:
        args.report.write_text(content, encoding="utf-8")
    print(content, end="")
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
