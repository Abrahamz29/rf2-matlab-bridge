"""Run steady rolling in FEBio at a prescribed rotation rate or zero axle torque."""

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from xml.etree import ElementTree as ET

from build_platform import build_cache_value
from build_rolling import (
    MESH_PROFILES, add_friction_arguments, add_mesh_arguments, build_rolling_deck,
    load_friction_table, mesh_overrides,
)


NORMAL = re.compile(r"N O R M A L\s+T E R M I N A T I O N")
FIELDS = ("Fx", "Fy", "Fz", "Mx", "area0", "max_penetration", "stick", "slip", "dissipation_W", "time")


def contact_result(text, phase_end):
    if not NORMAL.search(text):
        raise ValueError("FEBio did not report normal termination")
    frames = []
    prefix = "TYRE_ALE_CONTACT_RESIDUAL "
    for line in text.splitlines():
        if not line.startswith(prefix):
            continue
        fields = dict(entry.split("=", 1) for entry in line[len(prefix):].split())
        if all(key in fields for key in FIELDS):
            frame = {key: float(fields[key]) for key in FIELDS}
            for key in ("My", "Mz"):
                if key in fields:
                    frame[key] = float(fields[key])
            if "limited" in fields:
                frame["limited"] = int(fields["limited"])
            if not all(map(math.isfinite, frame.values())):
                raise ValueError("FEBio reported a non-finite rolling contact result")
            frames.append(frame)
    if not frames or not math.isclose(frames[-1]["time"], phase_end, abs_tol=1e-10):
        raise ValueError("The contact result is missing at the final rolling time")
    result = frames[-1]
    if result["Fz"] < 0 or result["area0"] < 0 or result["dissipation_W"] < 0:
        raise ValueError("Expected nonnegative normal force, area and dissipation")
    return result


def bead_balance(path, manifest, report):
    support_ids = set(manifest["bead_start"]) | set(manifest["bead_end"])
    reactions = []
    moments = []
    seen = set()
    time = None
    with path.open() as stream:
        for line in stream:
            if line.startswith("*Time"):
                time = float(line.split("=")[1])
            elif time == manifest["spin_time"] and line.strip() and not line.startswith("*"):
                index, *values = line.split(",")
                index = int(index)
                if index in support_ids:
                    if index in seen:
                        raise ValueError(f"Duplicate bead reaction for node {index}")
                    seen.add(index)
                    x, y, z, fx, fy, fz = map(float, values)
                    reactions.append((fx, fy, fz))
                    moments.append((y * fz - z * fy, z * fx - x * fz, x * fy - y * fx))
    if seen != support_ids:
        raise ValueError("Missing bead reactions at final rolling time")
    force = tuple(math.fsum(components) for components in zip(*reactions, strict=True))
    torques = tuple(math.fsum(components) for components in zip(*moments, strict=True))
    gap = math.dist(force, [report["Fx"], report["Fy"], report["Fz"]])
    torque_gap = math.sqrt(math.fsum((value - report[key])**2 for key, value in zip(("Mx", "My", "Mz"), torques)
                                    if key in report))
    radius = max(math.hypot(*node[1:]) for node in manifest["nodes"])
    force_scale = max(1.0, report["Fz"])
    if not (gap < 1e-3 + 5e-4 * force_scale and torque_gap < 1e-4 + 5e-4 * force_scale * radius):
        raise ValueError(f"Contact and bead reactions disagree by {gap:g} N and {torque_gap:g} N m")
    return {"force_error_n": gap, "axle_torque_error_nm": abs(torques[0] - report["Mx"]),
            "moment_error_nm": torque_gap, "net_bead_force_n": force, "net_bead_moment_nm": torques,
            "net_bead_axle_torque_nm": torques[0]}


def road_frame(result, normal):
    sine, _, cosine = normal
    transformed = {
        "Fx": -result["Fy"],
        "Fy": cosine * result["Fx"] - sine * result["Fz"],
        "Fz": sine * result["Fx"] + cosine * result["Fz"],
    }
    if "My" in result and "Mz" in result:
        transformed.update(
            Mx=-result["My"],
            My=cosine * result["Mx"] - sine * result["Mz"],
            Mz=sine * result["Mx"] + cosine * result["Mz"],
        )
    return transformed


def bracketed_root(evaluate, lower, upper, tolerance, maximum_trials, residual_name="axle torque",
                   reject_indeterminate=False):
    """Find a zero while maintaining a sign bracket."""
    f_low, f_high = evaluate(lower), evaluate(upper)
    if reject_indeterminate and max(abs(f_low), abs(f_high)) <= tolerance:
        raise ValueError(f"{residual_name} is already within tolerance at both bracket ends. "
                         "The interval does not identify a free-rolling speed.")
    if abs(f_low) <= tolerance:
        return lower
    if abs(f_high) <= tolerance:
        return upper
    if (f_low < 0) == (f_high < 0):
        raise ValueError(f"No {residual_name} bracket. Residuals at {lower:g} and {upper:g} "
                         f"are {f_low:g} and {f_high:g}")
    weighted_low, weighted_high = f_low, f_high
    last_updated = None
    for _ in range(maximum_trials - 2):
        candidate = lower + (upper - lower) * abs(weighted_low) / (abs(weighted_low) + abs(weighted_high))
        if not lower < candidate < upper:
            candidate = lower + (upper - lower) / 2
        f_new = evaluate(candidate)
        if abs(f_new) <= tolerance:
            return candidate
        if (f_new < 0) == (f_low < 0):
            lower, f_low = candidate, f_new
            weighted_low = f_new
            weighted_high = weighted_high / 2 if last_updated == "lower" else f_high
            last_updated = "lower"
        else:
            upper, f_high = candidate, f_new
            weighted_high = f_new
            weighted_low = weighted_low / 2 if last_updated == "upper" else f_low
            last_updated = "upper"
    raise ValueError(f"{residual_name} tolerance {tolerance:g} was not reached "
                     f"after {maximum_trials} solves. Last bracket {lower:g} to {upper:g}.")


def run_febio(case, args, exe, env, input_args):
    linear_threads = getattr(args, "linear_threads", 1)
    timeout_s = getattr(args, "timeout_s", 3600)
    # The OpenMP build of SuperLU_MT uses the process's OpenMP team size.
    env = dict(env, OMP_NUM_THREADS=str(linear_threads), OMP_DYNAMIC="FALSE", OPENBLAS_NUM_THREADS="1")
    (case / "config.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<febio_config version="3.0"><default_linear_solver type="superlu_mt">'
        f'<nprocs>{linear_threads}</nprocs><permc_spec>3</permc_spec></default_linear_solver></febio_config>\n',
        encoding="utf-8",
    )
    command = [exe, "-config", "config.xml", "-import", args.plugin.resolve(strict=True), *input_args]
    with (case / "console.txt").open("xb") as stream:
        try:
            result = subprocess.run(command, cwd=case, env=env, stdin=subprocess.DEVNULL,
                                    stdout=stream, stderr=subprocess.STDOUT, timeout=timeout_s)
        except subprocess.TimeoutExpired as error:
            raise RuntimeError(f"FEBio exceeded {timeout_s:g} s. See {case / 'console.txt'}") from error
    if result.returncode:
        raise RuntimeError(f"FEBio returned {result.returncode}. See {case / 'console.txt'}")
    text = (case / "console.txt").read_text(errors="replace")
    if not NORMAL.search(text):
        raise RuntimeError(f"FEBio did not complete {case}. See its console log.")
    return text


def prepare_checkpoint(config, args, friction_table, speed, case, exe, env, *, footprint=False):
    road_x, road_y = (0.0, 0.0) if footprint else (args.road_x, args.road_y)
    deck, _ = build_rolling_deck(
        config, args.mesh_profile, speed, road_x, road_y, args.mu, args.tangential_penalty,
        friction_table, args.camber_deg, mesh_override=mesh_overrides(args),
        contact_angular_subdivisions=getattr(args, "contact_angular_subdivisions", 1),
        contact_profile_subdivisions=getattr(args, "contact_profile_subdivisions", 1),
        separate_velocity_curves=footprint,
    )
    steps = deck.find("Step")
    steps.remove(steps[-1])
    if not footprint:
        steps.remove(steps[-1])
    case.mkdir()
    ET.ElementTree(deck).write(case / "model.feb", encoding="utf-8", xml_declaration=True)
    phase = "footprint" if footprint else "inflation"
    print(f"FEBio checkpoint after {phase}", flush=True)
    run_febio(case, args, exe, env, ["-i", "model.feb", "-dump=2", "state.dmp", "-o", "model.log"])
    checkpoint = case / "state.dmp"
    if not checkpoint.is_file() or checkpoint.stat().st_size == 0:
        raise RuntimeError(f"Missing {phase} checkpoint in {case}")
    return case


def write_restart(case, deck, checkpoint, *, footprint=False):
    # FEBio appends its logs and plot data to files in the case directory.
    # Each worker gets its own files, including its own writable dump archive.
    output_files = [record.get("file") for record in deck.findall("Output/logfile/*")]
    for name in ("state.dmp", "model.log", "model.xplt", *output_files):
        shutil.copyfile(checkpoint / name, case / name)
    restart = ET.Element("febio_restart", version="4.0")
    ET.SubElement(restart, "Archive").text = "state.dmp"
    if footprint:
        # FEBio restores the scalar multiplier from the archive and replaces
        # controllers by ID. Leave the angular speed and friction ramp intact.
        data = ET.SubElement(restart, "LoadData")
        for axis in ("road_x", "road_y"):
            ident = deck.find(f"Contact/contact/{axis}").get("lc")
            data.append(deck.find(f"LoadData/load_controller[@id='{ident}']"))
    appended = ET.SubElement(restart, "Step")
    count = 1 if footprint else 2
    appended.extend(list(deck.find("Step"))[-count:])
    # FEBio 4.13 can crash when appending plot data for restored rigid-body
    # output and custom contact. Restarted steps still write their node logs.
    for control in appended.findall("step/Control"):
        ET.SubElement(control, "plot_level").text = "PLOT_NEVER"
    ET.indent(restart)
    ET.ElementTree(restart).write(case / "restart.feb", encoding="utf-8", xml_declaration=True)


def run_case(config, args, friction_table, speed, case, exe, env, checkpoint, *, footprint=False):
    deck, manifest = build_rolling_deck(
        config, args.mesh_profile, speed, args.road_x, args.road_y, args.mu, args.tangential_penalty,
        friction_table, args.camber_deg, mesh_override=mesh_overrides(args),
        contact_angular_subdivisions=getattr(args, "contact_angular_subdivisions", 1),
        contact_profile_subdivisions=getattr(args, "contact_profile_subdivisions", 1),
        separate_velocity_curves=footprint,
    )
    case.mkdir()
    ET.ElementTree(deck).write(case / "model.feb", encoding="utf-8", xml_declaration=True)
    (case / "mesh.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    input_args = ["-i", "model.feb"]
    if checkpoint is not None:
        write_restart(case, deck, checkpoint, footprint=footprint)
        input_args = ["-r", "restart.feb", "-o", "model.log"]
    checkpoint_stride = getattr(args, "checkpoint_stride", None)
    if checkpoint_stride is not None:
        input_args.extend([f"-dump_stride={checkpoint_stride}", "-dump=1", "state.dmp"])
    print(f"FEBio case {case.name}, angular speed {speed:.9g} rad/s", flush=True)
    console = run_febio(case, args, exe, env, input_args)
    report = contact_result(console, manifest["spin_time"])
    report["balance"] = bead_balance(case / "nodes.csv", manifest, report)
    report["road_frame"] = road_frame(report, manifest["road_normal"])
    report["camber_deg"] = args.camber_deg
    report.update(angular_speed_rad_s=speed, case=case.name,
                  plate_travel_m=config["operating_point"]["plate_travel_m"])
    return report


def add_solver_arguments(parser):
    parser.add_argument("--linear-threads", type=int, default=1, help="SuperLU worker threads per FEBio process")
    parser.add_argument("--timeout-s", type=int, default=3600, help="Time limit per FEBio solve")
    parser.add_argument("--checkpoint-stride", type=int, help="Save an FEBio restart archive after this many accepted increments")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mesh-profile", choices=MESH_PROFILES, default="tiny")
    speed = parser.add_mutually_exclusive_group(required=True)
    speed.add_argument("--angular-speed", type=float)
    speed.add_argument("--free-roll", type=float, nargs=2, metavar=("LOWER_RAD_S", "UPPER_RAD_S"))
    parser.add_argument("--road-x", type=float, default=0.0, help="Axial road velocity in m/s")
    parser.add_argument("--road-y", type=float, required=True, help="Longitudinal road velocity in m/s")
    parser.add_argument("--camber-deg", type=float, default=0.0)
    add_mesh_arguments(parser)
    add_friction_arguments(parser)
    add_solver_arguments(parser)
    parser.add_argument("--tangential-penalty", type=float, default=5e8)
    parser.add_argument("--torque-tolerance", type=float, default=0.05, help="Axle torque in N m")
    parser.add_argument("--maximum-trials", type=int, default=16)
    parser.add_argument("--vertical-load", type=float, help="Target road normal force in N")
    parser.add_argument("--plate-travel-bracket", type=float, nargs=2, metavar=("LOWER_M", "UPPER_M"))
    parser.add_argument("--load-tolerance", type=float, help="Normal force tolerance in N")
    parser.add_argument(
        "--reuse-inflation", action="store_true",
        help="Reuse the inflated state. Subsequent steps write numerical logs without appending XPLT.",
    )
    args = parser.parse_args()
    if args.linear_threads < 1 or args.timeout_s < 1:
        parser.error("--linear-threads and --timeout-s must be positive")
    if args.checkpoint_stride is not None and args.checkpoint_stride < 1:
        parser.error("--checkpoint-stride must be positive")
    if args.free_roll:
        lower, upper = args.free_roll
        if not (math.isfinite(lower) and math.isfinite(upper) and lower < upper and lower * upper > 0):
            parser.error("--free-roll needs two ordered finite speeds of the same nonzero sign")
        if not math.isfinite(args.torque_tolerance) or args.torque_tolerance <= 0 or args.maximum_trials < 3:
            parser.error("Free-roll search needs a positive torque tolerance and at least three solves")
        if not math.isfinite(args.road_y) or args.road_y * lower <= 0:
            parser.error("Free rolling requires a nonzero longitudinal road velocity with the same sign as the spin")
    if args.maximum_trials < 3:
        parser.error("--maximum-trials must be at least three")
    if args.vertical_load is not None and (not math.isfinite(args.vertical_load) or args.vertical_load <= 0):
        parser.error("--vertical-load must be finite and positive")
    if args.vertical_load is None and (args.plate_travel_bracket or args.load_tolerance is not None):
        parser.error("Travel bracket and load tolerance require --vertical-load")
    if args.load_tolerance is not None and (not math.isfinite(args.load_tolerance) or args.load_tolerance <= 0):
        parser.error("--load-tolerance must be finite and positive")

    content = args.model.read_bytes()
    config = json.loads(content)
    operating_point = config["operating_point"]
    initial_travel = operating_point["plate_travel_m"]
    travel_bracket = args.plate_travel_bracket or (0.6 * initial_travel, 1.4 * initial_travel)
    if args.vertical_load and not (0 < travel_bracket[0] < travel_bracket[1] < math.inf):
        parser.error("--plate-travel-bracket must describe two increasing positive finite travels")
    friction_table = load_friction_table(args.friction_table) if args.friction_table else None
    if args.free_roll and (args.mu == 0 or (friction_table and max(friction_table["coefficients"]) == 0)):
        parser.error("Free rolling requires a friction law that can transmit tangential force")
    plugin = args.plugin.resolve(strict=True)
    build = (args.toolchain / "native-build").resolve(strict=True)
    exe = (build / "bin" / "febio4.exe").resolve(strict=True)
    compiler = Path(build_cache_value(build / "CMakeCache.txt", "CMAKE_CXX_COMPILER")).resolve(strict=True)
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join((str(compiler.parent), str(exe.parent), env["PATH"]))
    args.out.mkdir(parents=True)
    checkpoint = args.out / "inflated" if args.reuse_inflation else None
    if checkpoint is not None:
        start_speed = args.free_roll[0] if args.free_roll else args.angular_speed
        prepare_checkpoint(config, args, friction_table, start_speed, checkpoint, exe, env)
    runs = {}
    selected_by_speed = {}

    def simulate(omega, travel):
        key = (omega, travel)
        if key not in runs:
            case = args.out / f"case-{len(runs) + 1:02d}"
            settings = dict(config, operating_point=dict(operating_point, plate_travel_m=travel))
            runs[key] = run_case(settings, args, friction_table, omega, case, exe, env, checkpoint)
            (args.out / "cases.json").write_text(json.dumps(list(runs.values()), indent=2) + "\n", encoding="utf-8")
        return runs[key]

    def evaluate(omega):
        if omega not in selected_by_speed:
            travel = initial_travel
            if args.vertical_load is not None:
                target = args.vertical_load
                tolerance = args.load_tolerance if args.load_tolerance is not None else 0.005 * target

                def normal_force_residual(distance):
                    return simulate(omega, distance)["road_frame"]["Fz"] - target

                if not travel_bracket[0] <= travel <= travel_bracket[1] or abs(normal_force_residual(travel)) > tolerance:
                    travel = bracketed_root(normal_force_residual, *travel_bracket, tolerance,
                                           args.maximum_trials, "vertical force")
            selected_by_speed[omega] = simulate(omega, travel)
        state = selected_by_speed[omega]
        if state["road_frame"]["Fz"] <= 0 or state["area0"] <= 0:
            raise ValueError("The converged operating point has no road contact")
        return state["Mx"]

    if args.free_roll:
        selected = bracketed_root(evaluate, *args.free_roll, args.torque_tolerance, args.maximum_trials,
                                  reject_indeterminate=True)
    else:
        selected = args.angular_speed
        evaluate(selected)
    report = {
        "status": "passed",
        "model_input_sha256": sha256(content).hexdigest(),
        "plugin_sha256": sha256(plugin.read_bytes()).hexdigest(),
        "result": selected_by_speed[selected],
        "mode": "free_roll" if args.free_roll else "prescribed_speed",
    }
    if args.free_roll:
        report["effective_rolling_radius_m"] = abs(args.road_y / selected)
    if args.vertical_load is not None:
        report["target_vertical_load_n"] = args.vertical_load
    encoded = json.dumps(report, indent=2, allow_nan=False)
    (args.out / "report.json").write_text(encoded + "\n", encoding="utf-8")
    print(encoded)


if __name__ == "__main__":
    main()
