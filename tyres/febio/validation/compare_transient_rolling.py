"""Verify settled windows of a native transient FEBio rolling reference."""

import argparse
from bisect import bisect_left
import json
import math
from pathlib import Path

from check_platform import NORMAL
from compare_rolling_mesh import MESH_AXES, load_case


FIELDS = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")


def frames(path, width):
    history = {}
    time = None
    with path.open() as stream:
        for line in stream:
            if line.startswith("*Time"):
                time = float(line.split("=")[1])
                if not math.isfinite(time) or time in history:
                    raise ValueError(f"{path} contains duplicate or invalid times")
                history[time] = {}
            elif time is not None and line.strip() and not line.startswith("*"):
                ident, *columns = line.strip().split(",")
                row = tuple(map(float, columns))
                body = int(ident)
                if len(row) != width or not all(map(math.isfinite, row)) or body in history[time]:
                    raise ValueError(f"Invalid record in {path} at {time}")
                history[time][body] = row
    if not history or list(history) != sorted(history):
        raise ValueError(f"Expected ordered history in {path}")
    return history


def lagrange_wrenches(text, times):
    result = []
    for line in text.splitlines():
        if line.startswith("TYRE_LAGRANGE_CONTACT "):
            record = dict(field.split("=", 1) for field in line.split()[1:])
            result.append(tuple(float(record[key]) for key in ("time", *FIELDS)))
    if len(result) != len(times) or not all(
        math.isclose(row[0], time, rel_tol=0, abs_tol=5e-8) and all(map(math.isfinite, row))
        for row, time in zip(result, times)
    ):
        raise ValueError("Lagrange contact must report a finite wrench at every accepted FEBio time")
    return [row[1:] for row in result]


def interpolate(times, rows, position):
    high = bisect_left(times, position)
    if high < len(times) and times[high] == position:
        return rows[high]
    if high == 0 or high == len(times):
        raise ValueError("The measurement window exceeds the logged time span")
    low = high - 1
    ratio = (position - times[low]) / (times[high] - times[low])
    return tuple(a + ratio * (b - a) for a, b in zip(rows[low], rows[high], strict=True))


def window_samples(times, rows, start, end):
    if end <= start:
        raise ValueError("The time window must have positive duration")
    inside = [(time, row) for time, row in zip(times, rows, strict=True) if start < time < end]
    return [(start, interpolate(times, rows, start)), *inside, (end, interpolate(times, rows, end))]


def time_mean(times, rows, start, end):
    points = window_samples(times, rows, start, end)
    return tuple(
        math.fsum((t1 - t0)*(row0[i] + row1[i])*0.5
                  for (t0, row0), (t1, row1) in zip(points, points[1:])) / (end - start)
        for i in range(len(rows[0]))
    )


def origin_wrench(load, position):
    fx, fy, fz, mx, my, mz = load
    x, y, z = position
    return fx, fy, fz, mx + y*fz - z*fy, my + z*fx - x*fz, mz + x*fy - y*fx


def component_errors(deltas, peaks, force_limit, moment_limit):
    result = {}
    for key, deviation, peak in zip(FIELDS, deltas, peaks, strict=True):
        force = key.startswith("F")
        near_zero = 1.0 if force else 0.05
        percent = None if peak < near_zero else 100 * deviation / peak
        result[key] = {"absolute": deviation, "percent": percent,
                       "passes": deviation <= near_zero if percent is None else
                       percent <= (force_limit if force else moment_limit)}
    return result


def differences(candidate, reference, force_limit, moment_limit):
    return component_errors([abs(a - b) for a, b in zip(candidate, reference, strict=True)],
                            [abs(value) for value in reference], force_limit, moment_limit)


def pointwise_differences(candidate, reference):
    test_times, test_loads = zip(*candidate, strict=True)
    ref_times, ref_loads = zip(*reference, strict=True)
    bounds = ((test_times[0], ref_times[0]), (test_times[-1], ref_times[-1]))
    if not all(math.isclose(a, b, rel_tol=0, abs_tol=5e-8) for a, b in bounds):
        raise ValueError("The rolling histories must cover the same complete revolution")
    start = max(bounds[0])
    end = min(bounds[1])
    # Between consecutive knots both histories are linear. The union of their
    # knots and the shared endpoints therefore contains all possible maxima.
    samples = sorted({start, end} | {t for t in (*test_times, *ref_times) if start < t < end})
    actual = [interpolate(test_times, test_loads, t) for t in samples]
    expected = [interpolate(ref_times, ref_loads, t) for t in samples]
    peaks = [max(abs(row[i]) for row in expected) for i in range(len(FIELDS))]
    deltas = [max(abs(a[i] - b[i]) for a, b in zip(actual, expected, strict=True)) for i in range(len(FIELDS))]
    errors = component_errors(deltas, peaks, 3, 5)
    return {key: dict(errors[key], reference_peak=peak) for key, peak in zip(FIELDS, peaks, strict=True)}


def verify(case_directory, ale_directory=None, vertical_load=None, *, include_history=False):
    if vertical_load is not None and (ale_directory is None or not math.isfinite(vertical_load) or vertical_load <= 0):
        raise ValueError("A matched normal load requires an ALE case and a positive finite target")
    manifest = json.loads((case_directory / "mesh.json").read_text())
    setup = manifest["transient"]
    console = (case_directory / "console.txt").read_bytes()
    encoding = "utf-16" if console.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    text = console.decode(encoding, errors="replace")
    if not NORMAL.search(text):
        raise ValueError("The native run has not terminated normally")
    motion = frames(case_directory / "rigid_kinematics.csv", 9)
    ids = setup["road_id"], setup["rim_id"]
    times = list(motion)
    if any(any(body not in motion[t] for body in ids) for t in times):
        raise ValueError("The kinematics must contain both rigid bodies at each accepted time")
    uses_lagrange = setup.get("contact") == "tyre-lagrange-plane"
    if uses_lagrange:
        times = [time for time in times if time > 0]
        if not times:
            raise ValueError("The Lagrange run has no accepted time increments")
        loads = lagrange_wrenches(text, times)
    else:
        forces = frames(case_directory / "rigid_reactions.csv", 6)
        if list(forces) != times or any(any(body not in forces[t] for body in ids) for t in times):
            raise ValueError("Reactions and kinematics must contain both rigid bodies at all the same times")
        # Native road reactions use the contact force on the tyre. Shift the
        # reported road moment from its current centre of mass to the axle origin.
        loads = [origin_wrench(forces[t][ids[0]], motion[t][ids[0]][:3]) for t in times]
    end = times[-1]
    if abs(end - setup["end_s"]) > max(1e-8, setup["dt_s"]*0.01):
        raise ValueError("The final time differs from the native deck")
    road_id, rim_id = ids
    sine, _, cosine = manifest.get("road_normal", (0, 0, 1))
    diagnostics = {"contact": setup.get("contact", "sliding-elastic"),
                   "model_input_sha256": manifest.get("model_input_sha256")}
    if setup.get("contact") == "sliding-facet-on-facet":
        rolling_loads = [load for t, load in zip(times, loads, strict=True) if t > setup["roll_start_s"]]
        peak_shear = max(math.hypot(cosine*load[0] - sine*load[2], load[1]) for load in rolling_loads)
        peak_normal = max(sine*load[0] + cosine*load[2] for load in rolling_loads)
        if peak_shear > 1e-6 or peak_normal <= 0:
            raise ValueError("The native frictionless rolling contact failed the road-normal check")
        diagnostics["frictionless_check"] = {"peak_shear_n": peak_shear, "peak_normal_n": peak_normal}
    period = setup["period_s"]
    start = end - 2*period
    velocity_start = start if start >= setup["ramp_end_s"] else (setup["ramp_end_s"] + end)/2
    velocities = []
    for t in times:
        vx, vy, vz = motion[t][road_id][3:6]
        velocities.append((cosine*vx - sine*vz, vy, sine*vx + cosine*vz, motion[t][rim_id][6]))
    velocity = time_mean(times, velocities, velocity_start, end)
    commanded = (setup.get("road_x_m_s", 0), setup["road_y_m_s"], 0, setup["angular_speed_rad_s"])
    labels = ("band_lateral_m_s", "band_longitudinal_m_s", "band_normal_m_s", "rim_angular_rad_s")
    motion_checks = {
        label: {"measured": measured, "commanded": target,
                "passes": math.isclose(measured, target, rel_tol=0.005, abs_tol=1e-5)}
        for label, measured, target in zip(labels, velocity, commanded, strict=True)
    }
    diagnostics["kinematics"] = motion_checks
    if start < setup["ramp_end_s"]:
        return {"status": "needs_two_full_revolutions", "available_at_speed_s": end - setup["ramp_end_s"],
                "required_at_speed_s": 2*period, "model": manifest["name"], **diagnostics}
    first = time_mean(times, loads, start, start + period)
    second = time_mean(times, loads, start + period, end)
    last_revolution = window_samples(times, loads, start + period, end)
    if not all(item["passes"] for item in motion_checks.values()):
        raise ValueError(f"The native kinematics differ from the prescribed velocities: {motion_checks}")
    settling = differences(first, second, 2, 2)
    max_step = max(t1 - t0 for t0, t1 in zip(times, times[1:]) if t1 > start and t0 < end)
    report = {
        "status": "settled" if all(item["passes"] for item in settling.values()) else "needs_settling",
        "model": manifest["name"], "window_s": [start, start + period, end],
        "first_revolution": dict(zip(FIELDS, first, strict=True)),
        "second_revolution": dict(zip(FIELDS, second, strict=True)),
        "settling": settling, "maximum_logged_step_s": max_step,
        **diagnostics,
    }
    if include_history:
        report["last_revolution_history"] = last_revolution
    if ale_directory is not None:
        ale_mesh, ale = load_case(ale_directory)
        native_model = manifest.get("model_input_sha256")
        ale_model = ale_mesh.get("model_input_sha256")
        if native_model and ale_model and native_model != ale_model:
            raise ValueError("The native and ALE cases use different tyre model inputs")
        report["ale_model_input_sha256"] = ale_model
        ale_operating = dict(ale_mesh["operating_point"])
        native_operating = dict(manifest["operating_point"])
        if vertical_load is not None:
            ale_operating.pop("plate_travel_m")
            native_operating.pop("plate_travel_m")
        if (ale_mesh["name"] != manifest["name"] or ale_operating != native_operating
                or ale_mesh["camber_deg"] != manifest.get("camber_deg", 0)
                or ale_mesh["rolling_contact"]["model"] != "coulomb"
                or ale_mesh["rolling_contact"]["mu"] != setup["mu"]
                or math.dist(ale_mesh["rolling_contact"]["road_velocity_m_s"], commanded[:2]) > 1e-6
                or abs(ale_mesh["angular_speed_rad_s"] - setup["angular_speed_rad_s"]) > 1e-6):
            raise ValueError("The native and ALE configurations have different operating inputs")
        if vertical_load is not None:
            native_normal = sine*second[0] + cosine*second[2]
            ale_normal = sine*ale["Fx"] + cosine*ale["Fz"]
            if max(abs(native_normal - vertical_load), abs(ale_normal - vertical_load)) > 0.005 * vertical_load:
                raise ValueError("The native and ALE cases must reach the target normal load within 0.5 percent")
            report["normal_load_n"] = {"target": vertical_load, "native": native_normal, "ale": ale_normal}
        steady = tuple(ale[name] for name in FIELDS)
        errors = differences(steady, second, 3, 5)
        pointwise = pointwise_differences([(start + period, steady), (end, steady)], last_revolution)
        report["ale_vs_native"] = errors
        report["ale_vs_native_pointwise"] = pointwise
        matching_penalty = True
        if setup["mu"] > 0:
            if uses_lagrange:
                native_penalty = setup["tangential_penalty_pa_per_m"]
            else:
                # Stock sliding-elastic uses the normal penalty for stick as well.
                native_penalty = manifest["operating_point"].get("normal_penalty_pa_per_m", 2e9)
            ale_penalty = ale_mesh["rolling_contact"]["tangential_penalty_pa_per_m"]
            matching_penalty = native_penalty == ale_penalty
            report["tangential_penalty_pa_per_m"] = {"native": native_penalty, "ale": ale_penalty,
                                                      "matches": matching_penalty}
        matching_quadrature = True
        if uses_lagrange:
            rules = {key: {"native": setup.get(key, 1), "ale": ale_mesh["rolling_contact"].get(key, 1)}
                     for key in ("angular_subdivisions", "profile_subdivisions")}
            matching_quadrature = all(rule["native"] == rule["ale"] for rule in rules.values())
            report["contact_quadrature"] = rules
        if report["status"] == "settled":
            if matching_penalty and matching_quadrature:
                passes = all(row["passes"] for row in (*errors.values(), *pointwise.values()))
                report["status"] = "passed" if passes else "needs_agreement"
            else:
                report["status"] = "needs_matching_contact_inputs"
    return report


def native_refinement(fine_dir, coarse_dir, fine_report, kind):
    fine, coarse = (json.loads((folder / "mesh.json").read_text()) for folder in (fine_dir, coarse_dir))
    if (fine["name"] != coarse["name"] or fine["operating_point"] != coarse["operating_point"]
            or fine.get("camber_deg", 0) != coarse.get("camber_deg", 0)):
        raise ValueError("Compare the same tyre and operating point for native refinement")
    if fine.get("model_input_sha256") != coarse.get("model_input_sha256"):
        raise ValueError("Native refinement requires the same model input")
    fine_setup, coarse_setup = (dict(manifest["transient"]) for manifest in (fine, coarse))
    for setup in (fine_setup, coarse_setup):
        setup.setdefault("contact", "sliding-elastic")
        setup.setdefault("road_x_m_s", 0)
        setup.setdefault("road_lateral_displacement_m", 0)
    fine_dt, coarse_dt = (setup.pop("dt_s") for setup in (fine_setup, coarse_setup))
    if fine_setup != coarse_setup:
        raise ValueError("Keep the native integration method, contact law, and speed programme fixed")
    changed = [name for name, key in MESH_AXES.items() if fine[key] != coarse[key]]
    if kind == "time" and (changed or fine_dt >= coarse_dt):
        raise ValueError("Time refinement requires the same mesh and a smaller time step limit")
    if kind == "mesh" and (fine_dt != coarse_dt or not changed or
                           any(len(fine[MESH_AXES[axis]]) <= len(coarse[MESH_AXES[axis]]) for axis in changed)):
        raise ValueError("Mesh refinement requires a refined mesh with the same time step limit")
    coarse_report = verify(coarse_dir, include_history=True)
    settled_statuses = ("settled", "passed", "needs_agreement", "needs_matching_contact_inputs")
    if fine_report["status"] not in settled_statuses or coarse_report["status"] != "settled":
        return {"status": "needs_settling", "fine_status": fine_report["status"], "coarse_status": coarse_report["status"]}
    fine_actual = fine_report["maximum_logged_step_s"]
    coarse_actual = coarse_report["maximum_logged_step_s"]
    if kind == "time" and fine_actual >= coarse_actual * (1 - 1e-6):
        return {"status": "needs_smaller_steps", "fine_maximum_step_s": fine_actual,
                "coarse_maximum_step_s": coarse_actual}
    deviations = differences([coarse_report["second_revolution"][key] for key in FIELDS],
                             [fine_report["second_revolution"][key] for key in FIELDS], 3, 5)
    pointwise = pointwise_differences(coarse_report["last_revolution_history"], fine_report["last_revolution_history"])
    passes = all(row["passes"] for row in (*deviations.values(), *pointwise.values()))
    return {
        "status": "passed" if passes else "needs_refinement",
        "changed_axes": changed, "fine_maximum_step_s": fine_actual, "coarse_maximum_step_s": coarse_actual,
        "deviations": deviations, "pointwise_deviations": pointwise,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_directory", type=Path)
    parser.add_argument("--ale", type=Path)
    parser.add_argument("--vertical-load", type=float, help="Match measured normal loads near this target in N")
    parser.add_argument("--time-coarse", type=Path, help="Same native mesh with a larger time step limit")
    parser.add_argument("--mesh-coarse", type=Path, help="Coarser native mesh with the same time step limit")
    args = parser.parse_args()
    report = verify(args.case_directory, args.ale, args.vertical_load,
                    include_history=args.time_coarse is not None or args.mesh_coarse is not None)
    for kind, other in (("time", args.time_coarse), ("mesh", args.mesh_coarse)):
        if other is not None:
            report[f"{kind}_refinement"] = native_refinement(args.case_directory, other, report, kind)
    report.pop("last_revolution_history", None)
    if report["status"] in ("settled", "passed") and any(
        entry["status"] != "passed" for key, entry in report.items() if key.endswith("_refinement")
    ):
        report["status"] = "needs_refinement"
    encoded = json.dumps(report, indent=2, allow_nan=False)
    (args.case_directory / "reference-verification.json").write_text(encoded + "\n", encoding="utf-8")
    print(encoded)
    if report["status"] not in ("settled", "passed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
