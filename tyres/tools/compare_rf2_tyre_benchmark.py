"""Compare five native tTool batches with timed MATLAB R1 runs."""

import argparse
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
from statistics import median


ROOT = Path(__file__).resolve().parents[2]
INI = ROOT / "tyres/scenarios/ttool/reconstruction/r1_fixed_hub_benchmark.ini"
NATIVE = ROOT / "references/rf2-reconstruction/r1-fixed-hub-benchmark-native-20261206.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc(value):
    timestamp = datetime.fromisoformat(value)
    if timestamp.utcoffset() is None or timestamp.utcoffset().total_seconds() != 0:
        raise ValueError(f"Expected UTC timestamp: {value}")
    return timestamp


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def compare(directory, provenance_path, matlab_path):
    provenance = load_json(provenance_path)
    matlab = load_json(matlab_path)
    workload = provenance["workload"]
    steps = workload["steps_per_case"]
    repetitions = workload["cases_per_batch"]
    ini_hash = hashlib.sha256(INI.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    if provenance["ini_sha256"] != ini_hash or matlab["tgmSha256"] != provenance["tgm_sha256"]:
        raise ValueError("Native INI and MATLAB TGM must match the measured fixture.")
    if len(provenance["batches"]) != len(matlab["rows"]) or matlab["nativeOnly"]:
        raise ValueError("Expected matched repetitions of the measured hybrid backend.")
    programme = matlab["programme"]
    physical_steps = matlab.get("samplePhysicalSteps", [1, steps])
    if physical_steps not in ([1, steps], [2, steps+1]):
        raise ValueError("Expected the native physical scoring window or a recorded legacy MATLAB window.")
    if (programme["steps"] != physical_steps[1] or not all(programme[name] for name in
            ("thermal_enabled", "wear_enabled", "rigid_ring_enabled")) or
            matlab["backend"] not in ("hybrid_c_bristle", "hybrid_c_primitives",
                                      "hybrid_c_patch", "hybrid_c_contact", "hybrid_c_collision",
                                      "hybrid_c_pool", "hybrid_c_thermal", "hybrid_c_friction")):
        raise ValueError("Expected the five measured coupled fixed-hub hybrid runs.")

    expected = {
        "Sample Rate": workload["sample_rate_hz"], "Thermodynamics": 1, "Wear": 1,
        "Rigid Ring Dynamics": 1, "Free Rolling": 0, "Goal Load (N)": -1,
        "Long Vel (m/s)": programme["longitudinal_velocity_m_s"],
        "Lat Vel (m/s)": 0, "Camber (deg)": 0,
        "Nominal Radius (m)": programme["nominal_radius_m"],
        "Deflection (m)": programme["deflection_m"],
        "Slip Ratio (%)": 100 * programme["slip_ratio"],
        "Gauge Pressure (kPa)": programme["gauge_pressure_pa"] / 1000,
        "Temperature (C)": programme["gas_temperature_k"] - 273.15,
        "RealRoad Groove": 0, "RealRoad Marbles": 0, "RealRoad Water Depth": 0,
        "RealRoad Temperature (C)": 25, "Weather Ambient Temperature (C)": 25,
    }
    native_force_records = []
    native_torque_records = []
    native_times = []
    previous_rows = []
    for batch in provenance["batches"]:
        folder = directory / batch["folder"]
        path = folder / "CustomRealtimeTable.csv"
        if sha(path) != batch["csv_sha256"]:
            raise ValueError(f"Native CSV hash mismatch: {path}")
        with path.open(newline="", encoding="utf-8-sig") as file:
            rows = list(csv.DictReader(file))
        if len(rows) != len(previous_rows) + repetitions or rows[:len(previous_rows)] != previous_rows:
            raise ValueError("Expected exactly five newly appended native results per action.")
        for row in rows[len(previous_rows):]:
            if any(not math.isclose(float(row[key]), value, rel_tol=0.0, abs_tol=1e-8)
                   for key, value in expected.items()):
                raise ValueError(f"Native settings differ from MATLAB in {batch['folder']}.")
            native_force_records.append([
                float(row["Lat Force (N)"]),
                float(row["Vertical Force (N)"]),
                -float(row["Long Force (N)"]),
            ])
            native_torque_records.append([float(row["Roll Resist Torque (Nm)"]),
                float(row["Aligning Torque (Nm)"]), -float(row["Overturning Torque (Nm)"])])
        for number in range(repetitions):
            low = read_index(folder / f"CustomRealtimeMinimum{number:03}.txt") - number
            high = read_index(folder / f"CustomRealtimeMaximum{number:03}.txt") - number
            if abs(low - 1 / (steps + 1)) > 1e-6 or abs(high - steps / (steps + 1)) > 1e-6:
                raise ValueError(f"Unexpected native step range in {batch['folder']}.")
        previous_rows = rows
        start = utc(batch["click_before_utc"])
        sent = utc(batch["click_after_utc"])
        end = utc(batch["csv_write_utc"])
        if not start <= sent < end:
            raise ValueError("Invalid native timing bracket.")
        native_times.append([(end - sent).total_seconds(), (end - start).total_seconds()])

    native_batch = [median(column) for column in zip(*native_times, strict=True)]
    native_case = [value / repetitions for value in native_batch]
    matlab_times = [run["matlabSeconds"] for run in matlab["rows"]]
    solve_times = [run["solveSeconds"] for run in matlab["rows"]]
    if any(not 0 < run["solveSeconds"] <= run["matlabSeconds"] < math.inf for run in matlab["rows"]):
        raise ValueError("Invalid MATLAB timing.")
    use_hub = all("meanHubForceNativeXYZ_N" in run for run in matlab["rows"])
    force_key = "meanHubForceNativeXYZ_N" if use_hub else "meanForceNativeXYZ_N"
    matlab_force = [median(column) for column in zip(
        *(run[force_key] for run in matlab["rows"]), strict=True)]
    native_force = [median(column) for column in zip(*native_force_records, strict=True)]
    result = {
        "schema": 1, "profile": provenance["profile"], "processor": provenance["processor"],
        "tgm_sha256": provenance["tgm_sha256"], "ini_sha256": provenance["ini_sha256"],
        "matlab_version": matlab["matlabVersion"], "matlab_backend": matlab["backend"],
        "steps_per_case": steps, "cases_per_native_batch": repetitions,
        "matlab_integrated_steps": programme["steps"],
        "matlab_mean_physical_steps": physical_steps,
        "native_mean_physical_steps": [2, steps+1],
        "native_batches_click_to_csv_seconds": native_times,
        "native_median_batch_seconds_interval": native_batch,
        "native_median_seconds_per_case_interval": native_case,
        "matlab_call_seconds": matlab_times, "matlab_median_call_seconds": median(matlab_times),
        "matlab_solve_seconds": solve_times, "matlab_median_solve_seconds": median(solve_times),
        "matlab_call_to_native_seconds_ratio_interval": [median(matlab_times) / native_case[1],
                                                        median(matlab_times) / native_case[0]],
        "native_mean_forces_median_xyz_N": native_force,
        "matlab_mean_forces_median_xyz_N": matlab_force,
        "force_measure_matlab": "hub_reaction" if use_hub else "contact_resultant",
        "force_measure_native": "hub_reaction",
        "mean_force_difference_matlab_minus_native_xyz_N": [
            a - b for a, b in zip(matlab_force, native_force, strict=True)],
        "scope": "Native tTool workflow against MATLAB hybrid call for the fixed-hub R1 case. "
                 "Native output aggregates samples; MATLAB retains a full trajectory and starts a Python process. "
                 "The numerical result is a mean-force comparison; the long native trajectory is unavailable."
    }
    if use_hub:
        native_torque = [median(column) for column in zip(*native_torque_records,strict=True)]
        matlab_torque = [median(column) for column in zip(
            *(run["meanHubTorqueNativeXYZ_Nm"] for run in matlab["rows"]), strict=True)]
        result.update(native_mean_hub_torques_xyz_Nm=native_torque,matlab_mean_hub_torques_xyz_Nm=matlab_torque,
                      mean_hub_torque_difference_xyz_Nm=[
                          a-b for a,b in zip(matlab_torque,native_torque,strict=True)])
    return result


def read_index(path):
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("Realtime Test Index="):
            return float(line.split("=", 1)[1])
    raise ValueError(f"Missing native test index in {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--native", type=Path, default=NATIVE)
    parser.add_argument("--matlab", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = json.dumps(compare(args.directory, args.native, args.matlab), indent=2, allow_nan=False)
    if args.out:
        with args.out.open("x", encoding="utf-8") as file:
            file.write(report + "\n")
    print(report)


if __name__ == "__main__":
    main()
