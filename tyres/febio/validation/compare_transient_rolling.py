"""Verify settled windows of a native transient FEBio rolling reference."""

import argparse
from bisect import bisect_left
import json
import math
from pathlib import Path

from check_platform import NORMAL
from compare_rolling_mesh import load_case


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


def interpolate(times, rows, position):
    high = bisect_left(times, position)
    if high < len(times) and times[high] == position:
        return rows[high]
    if high == 0 or high == len(times):
        raise ValueError("The measurement window exceeds the logged time span")
    low = high - 1
    ratio = (position - times[low]) / (times[high] - times[low])
    return tuple(a + ratio * (b - a) for a, b in zip(rows[low], rows[high], strict=True))


def time_mean(times, rows, start, end):
    if end <= start:
        raise ValueError("Mean time window must have positive duration")
    inside = [(time, row) for time, row in zip(times, rows, strict=True) if start < time < end]
    points = [(start, interpolate(times, rows, start)), *inside, (end, interpolate(times, rows, end))]
    return tuple(
        math.fsum((t1 - t0)*(row0[i] + row1[i])*0.5
                  for (t0, row0), (t1, row1) in zip(points, points[1:])) / (end - start)
        for i in range(len(rows[0]))
    )


def origin_wrench(load, position):
    fx, fy, fz, mx, my, mz = load
    x, y, z = position
    return fx, fy, fz, mx + y*fz - z*fy, my + z*fx - x*fz, mz + x*fy - y*fx


def differences(candidate, reference, force_limit, moment_limit):
    result = {}
    for key, test, expected in zip(FIELDS, candidate, reference, strict=True):
        force = key.startswith("F")
        deviation = abs(test - expected)
        near_zero = 1.0 if force else 0.05
        percent = None if abs(expected) < near_zero else 100 * deviation / abs(expected)
        result[key] = {"absolute": deviation, "percent": percent,
                       "passes": deviation <= near_zero if percent is None else
                       percent <= (force_limit if force else moment_limit)}
    return result


def verify(case_directory, ale_directory=None):
    manifest = json.loads((case_directory / "mesh.json").read_text())
    setup = manifest["transient"]
    text = (case_directory / "console.txt").read_text(errors="replace")
    if not NORMAL.search(text):
        raise ValueError("The native run has not terminated normally")
    forces = frames(case_directory / "rigid_reactions.csv", 6)
    motion = frames(case_directory / "rigid_kinematics.csv", 9)
    ids = setup["road_id"], setup["rim_id"]
    times = list(forces)
    if list(motion) != times or any(any(body not in forces[t] or body not in motion[t] for body in ids) for t in times):
        raise ValueError("Reactions and kinematics must contain both rigid bodies at all the same times")
    end = times[-1]
    if abs(end - setup["end_s"]) > max(1e-8, setup["dt_s"]*0.01):
        raise ValueError("The final time differs from the native deck")
    period = setup["period_s"]
    start = end - 2*period
    if start < setup["ramp_end_s"]:
        return {"status": "needs_two_full_revolutions", "available_at_speed_s": end - setup["ramp_end_s"],
                "required_at_speed_s": 2*period, "model": manifest["name"]}
    road_id, rim_id = ids
    # Native road reactions use the contact force on the tyre. Shift the
    # reported road moment from its current centre of mass to the axle origin.
    loads = [origin_wrench(forces[t][road_id], motion[t][road_id][:3]) for t in times]
    velocities = [(motion[t][road_id][4], motion[t][rim_id][6]) for t in times]
    first = time_mean(times, loads, start, start + period)
    second = time_mean(times, loads, start + period, end)
    velocity = time_mean(times, velocities, start, end)
    if not math.isclose(velocity[0], setup["road_y_m_s"], rel_tol=0.005, abs_tol=1e-5):
        raise ValueError("Native band did not reach prescribed speed")
    if not math.isclose(velocity[1], setup["angular_speed_rad_s"], rel_tol=0.005, abs_tol=1e-5):
        raise ValueError("Native rim did not reach prescribed rotation")
    settling = differences(first, second, 2, 2)
    report = {
        "status": "settled" if all(item["passes"] for item in settling.values()) else "needs_settling",
        "model": manifest["name"], "window_s": [start, start + period, end],
        "first_revolution": dict(zip(FIELDS, first, strict=True)),
        "second_revolution": dict(zip(FIELDS, second, strict=True)),
        "settling": settling,
    }
    if ale_directory is not None:
        ale_mesh, ale = load_case(ale_directory)
        if (ale_mesh["name"] != manifest["name"] or ale_mesh["operating_point"] != manifest["operating_point"]
                or ale_mesh["camber_deg"] != 0
                or ale_mesh["rolling_contact"]["model"] != "coulomb"
                or ale_mesh["rolling_contact"]["mu"] != setup["mu"]
                or math.dist(ale_mesh["rolling_contact"]["road_velocity_m_s"], (0, setup["road_y_m_s"])) > 1e-6
                or abs(ale_mesh["angular_speed_rad_s"] - setup["angular_speed_rad_s"]) > 1e-6):
            raise ValueError("The native and ALE configurations have different operating inputs")
        errors = differences([ale[name] for name in FIELDS], second, 3, 5)
        report["ale_vs_native"] = errors
        if report["status"] == "settled":
            report["status"] = "passed" if all(row["passes"] for row in errors.values()) else "needs_agreement"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_directory", type=Path)
    parser.add_argument("--ale", type=Path)
    args = parser.parse_args()
    report = verify(args.case_directory, args.ale)
    encoded = json.dumps(report, indent=2, allow_nan=False)
    (args.case_directory / "reference-verification.json").write_text(encoded + "\n", encoding="utf-8")
    print(encoded)
    if report["status"] not in ("settled", "passed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
