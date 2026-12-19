"""Calculate stationary force and moment cases from a tyre and handling scenario."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from types import SimpleNamespace

from build_platform import build_cache_value
from build_rolling import MESH_PROFILES, add_friction_arguments, add_mesh_arguments, load_friction_table, mesh_overrides
from run_rolling import add_solver_arguments, prepare_checkpoint, run_case


OVERRIDES = ("gauge_pressure_pa", "temperature_k", "plate_travel_m")
OUTPUT_COMPONENTS = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")


def operating_conditions(point):
    speed = point["speed_m_s"]
    kappa = point.get("slip_ratio", 0.0)
    alpha = point.get("slip_angle_deg", 0.0)
    gamma = point.get("camber_deg", 0.0)
    radius = point["reference_rolling_radius_m"]
    if not all(map(math.isfinite, (speed, kappa, alpha, gamma, radius))):
        raise ValueError("Handling coordinates must be finite")
    if not (speed > 0 and radius > 0 and kappa > -1 and abs(alpha) < 90 and abs(gamma) < 90):
        raise ValueError("Handling requires nonzero forward motion and rotation, positive radius, and angles below 90°")
    angle = math.radians(alpha)
    road_x = speed * math.sin(angle)
    road_y = speed * math.cos(angle)
    angular_speed = (1 + kappa) * road_y / radius
    return {
        "speed_m_s": speed, "slip_ratio": kappa, "slip_angle_deg": alpha, "camber_deg": gamma,
        "reference_rolling_radius_m": radius, "road_x": road_x, "road_y": road_y,
        "angular_speed_rad_s": angular_speed,
    }


def read_scenario(path, reference_radius_m=None):
    content = path.read_bytes()
    data = json.loads(content)
    if data["schema_version"] != 1 or not data["points"]:
        raise ValueError("A version 1 scenario needs at least one handling point")
    defaults = data.get("defaults", {})
    if reference_radius_m is not None:
        defaults = dict(defaults, reference_rolling_radius_m=reference_radius_m)
    points = [defaults | point for point in data["points"]]
    names = set()
    for point in points:
        name = point["name"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name) or name in names:
            raise ValueError(f"Handling point names must be distinct directory names: {name!r}")
        curve = point.get("curve", "handling")
        if not isinstance(curve, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", curve):
            raise ValueError(f"Invalid curve name for {name}: {curve!r}")
        if "reference_rolling_radius_m" not in point:
            raise ValueError(f"{name} requires a reference rolling radius in the scenario or --reference-radius-m")
        names.add(name)
        operating_conditions(point)
    return points, sha256(content).hexdigest()


def footprint_groups(tyre, points):
    """Find reusable states within one batch with a fixed tyre, mesh and friction law."""
    groups = {}
    for point in points:
        operating = tyre["operating_point"]
        conditions = tuple(point.get(key, operating[key]) for key in OVERRIDES)
        key = (*conditions, point.get("camber_deg", 0.0))
        groups.setdefault(key, []).append(point)
    return [group for group in groups.values() if len(group) > 1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--scenario", type=Path, required=True)
    parser.add_argument("--reference-radius-m", type=float, help="Default effective rolling radius for the scenario")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mesh-profile", choices=MESH_PROFILES, default="tiny")
    parser.add_argument("--jobs", type=int, default=1)
    parser.add_argument("--reuse-footprint", action="store_true",
                        help="Share loaded states across matching points. Restarted steps write logs without XPLT.")
    parser.add_argument("--tangential-penalty", type=float, default=2e8)
    add_mesh_arguments(parser)
    add_friction_arguments(parser)
    add_solver_arguments(parser)
    options = parser.parse_args()
    if min(options.jobs, options.linear_threads, options.timeout_s) < 1:
        parser.error("--jobs, --linear-threads, and --timeout-s must be positive")
    if options.checkpoint_stride is not None and options.checkpoint_stride < 1:
        parser.error("--checkpoint-stride must be positive")

    content = options.model.read_bytes()
    tyre = json.loads(content)
    points, scenario_hash = read_scenario(options.scenario, options.reference_radius_m)
    table = load_friction_table(options.friction_table) if options.friction_table else None
    native = (options.toolchain / "native-build").resolve(strict=True)
    exe = (native / "bin/febio4.exe").resolve(strict=True)
    plugin = options.plugin.resolve(strict=True)
    compiler = Path(build_cache_value(native / "CMakeCache.txt", "CMAKE_CXX_COMPILER")).resolve(strict=True)
    env = dict(os.environ)
    env["PATH"] = os.pathsep.join((str(compiler.parent), str(exe.parent), env["PATH"]))
    options.out.mkdir(parents=True)
    mesh_override = mesh_overrides(options)

    def case_inputs(point):
        inputs = operating_conditions(point)
        args = SimpleNamespace(
            mesh_profile=options.mesh_profile, mu=options.mu, tangential_penalty=options.tangential_penalty,
            plugin=plugin, camber_deg=inputs["camber_deg"], road_x=inputs["road_x"], road_y=inputs["road_y"],
            linear_threads=options.linear_threads, timeout_s=options.timeout_s,
            checkpoint_stride=options.checkpoint_stride, contact_angular_subdivisions=options.contact_angular_subdivisions,
            contact_profile_subdivisions=options.contact_profile_subdivisions,
            **mesh_override,
        )
        op = dict(tyre["operating_point"])
        op.update({key: point[key] for key in OVERRIDES if key in point})
        config = dict(tyre, operating_point=op)
        return inputs, args, config

    def calculate(point, checkpoint):
        inputs, args, config = case_inputs(point)
        op = config["operating_point"]
        path = options.out / point["name"]
        result = run_case(config, args, table, inputs["angular_speed_rad_s"], path, exe, env, checkpoint,
                          footprint=checkpoint is not None)
        if checkpoint is not None:
            result["footprint_checkpoint"] = checkpoint.relative_to(options.out).as_posix()
        if not all(key in result["road_frame"] for key in OUTPUT_COMPONENTS):
            raise RuntimeError("The selected plugin does not supply all three road-frame moments")
        if result["road_frame"]["Fz"] <= 0 or result["area0"] <= 0:
            raise ValueError("The converged handling point has no road contact")
        (path / "report.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        return {
            "name": point["name"], **inputs, **{key: op[key] for key in OVERRIDES},
            **result["road_frame"], "axle_torque_nm": result["Mx"],
            "dissipation_w": result["dissipation_W"], "area0_m2": result["area0"],
            "force_balance_error_n": result["balance"]["force_error_n"],
            "moment_balance_error_nm": result["balance"]["moment_error_nm"],
            "limited": result.get("limited", 0),
        }

    completed = []
    failures = {}
    checkpoints = {}
    checkpoint_errors = {}
    groups = footprint_groups(tyre, points) if options.reuse_footprint else []
    with ThreadPoolExecutor(max_workers=options.jobs) as executor:
        if groups:
            folder = options.out / "_footprints"
            folder.mkdir()
            pending = []
            for index, group in enumerate(groups, 1):
                inputs, args, config = case_inputs(group[0])
                future = executor.submit(prepare_checkpoint, config, args, table, inputs["angular_speed_rad_s"],
                                         folder / f"group-{index:03d}", exe, env, footprint=True)
                pending.append((group, future))
            for group, future in pending:
                try:
                    checkpoint = future.result()
                    checkpoints.update({point["name"]: checkpoint for point in group})
                except (OSError, RuntimeError, ValueError) as error:
                    checkpoint_errors.update({point["name"]: str(error) for point in group})
        futures = [(point["name"], executor.submit(calculate, point, checkpoints.get(point["name"]))) for point in points]
        for name, future in futures:
            try:
                completed.append(future.result())
            except (OSError, RuntimeError, ValueError) as error:
                failures[name] = str(error)
    if completed:
        with (options.out / "handling.csv").open("x", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=tuple(completed[0]))
            writer.writeheader()
            writer.writerows(completed)
    report = {
        "status": "incomplete" if failures else "passed", "model": tyre["name"], "mesh_profile": options.mesh_profile,
        "model_input_sha256": sha256(content).hexdigest(), "scenario_sha256": scenario_hash,
        "plugin_sha256": sha256(plugin.read_bytes()).hexdigest(), "completed": len(completed), "errors": failures,
        "mesh_overrides": mesh_override, "curves": {point["name"]: point.get("curve", "handling") for point in points},
        "reference_radius_m": options.reference_radius_m,
    }
    if options.reuse_footprint:
        report["footprint_checkpoints"] = {
            name: path.relative_to(options.out).as_posix() for name, path in checkpoints.items()
        }
        report["footprint_checkpoint_errors"] = checkpoint_errors
    encoded = json.dumps(report, indent=2, allow_nan=False)
    (options.out / "report.json").write_text(encoded + "\n", encoding="utf-8")
    print(encoded)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
