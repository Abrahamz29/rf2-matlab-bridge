"""M4. Check the FEBio contact tangent and tabulated friction against closed-form values."""
import argparse
from copy import deepcopy
from hashlib import sha256
from itertools import product
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from check_laminate import host
from check_platform import DT, records, require, run
from check_rolling_contact import CASES, DEPTH, MU, NODAL, fixture, reference


PRESSURES = (1e5, 3e5)
SPEEDS = (0.01, 0.5)
TEMPERATURES = (300, 350)

# Temperature, prescribed motions, exact effective coefficient and number of
# clamped points. The constructed table is affine on all three input axes.
TESTS = {
    "scalar": (320, CASES["combined"], MU, 0),
    "constant_table": (320, CASES["combined"], MU, 0),
    "cool": (310, CASES["combined"], 0.620, 0),
    "warm": (340, CASES["combined"], 0.650, 0),
    "limited_temperature": (370, CASES["combined"], 0.660, 16),
    "limited_speed": (320, (20, (-0.48, 1.36), DEPTH), 0.645, 16),
    "limited_pressure": (320, (20, (-0.24, 1.68), 4*DEPTH), 0.680, 16),
    "stick": (320, CASES["stick"], 0.573, 0),
    "partial": (320, CASES["partial"], 0.582, 0),
    "reverse": (320, CASES["reverse"], 0.582, 0),
}


def build(name, temperature, inputs):
    root, ring = fixture(*inputs)
    # First impose the flat geometry at rest. The tangent in step two must
    # see active quadrature points before any displacement correction.
    steps = root.find("Step")
    moving = steps[0]
    preload = deepcopy(moving)
    moving.set("id", "2")
    solver = preload.find("Control/solver")
    solver.attrib.pop("type")
    solver.remove(solver.find("angular_speed"))
    steps.insert(0, preload)
    contact = root.find("Contact/contact")
    ET.SubElement(contact, "check_tangent").text = "1"
    ET.SubElement(contact, "temperature_k").text = str(temperature)
    if name != "scalar":
        contact.remove(contact.find("fric_coeff"))
        coefficients = [MU if name == "constant_table" else 0.45 + 5e-7*p + 0.15*v + 0.001*(t-300)
                        for p, v, t in product(PRESSURES, SPEEDS, TEMPERATURES)]
        for key, values in (("pressure_pa", PRESSURES), ("speed_m_s", SPEEDS),
                            ("temperature_k", TEMPERATURES), ("coefficients", coefficients)):
            ET.SubElement(contact, "friction_" + key).text = ",".join(map(str, values))
    return root, ring


def markers(log, label):
    rows = re.findall(r"TYRE_ALE_" + label + r" (.*)", log)
    require(rows, f"Missing {label} marker in the rolling step")
    return [{k: float(v) for k, v in re.findall(r"(\w+)=(\S+)", line)} for line in rows]


def solve(path, name, test, exe, env, plugin):
    temperature, inputs, mu, clamped = test
    root, ring = build(name, temperature, inputs)
    log = run(path, root, exe, env, plugin)
    _, init, active = log.partition("TYRE_ALE_INIT")
    require(init, "Missing rolling solver")
    checks = markers(active, "TANGENT_CHECK")
    for row in checks:
        require(row["same_counts"] == 1, f"{name}: contact branch changed during differentiation")
        for key in ("shear", "normal"):
            error = row[key + "_error_N_m"]
            require(math.isfinite(error) and error >= 0 and 0 <= row[key + "_relative"] < 1e-6,
                    f"{name}: incorrect {key} tangent {row}")
    result = markers(active, "CONTACT_RESIDUAL")[-1]
    expected, _, _ = reference(ring, *inputs, mu=mu)
    expected.update(time=2*DT, limited=clamped)
    for key, value in expected.items():
        require(math.isclose(result[key], value, rel_tol=1e-7, abs_tol=1e-8),
                f"{name}: {key}={result[key]}, expected {value}")
    mobilized = math.hypot(result["Fx"], result["Fy"]) / result["Fz"]
    require(mobilized <= mu+1e-10 and result["dissipation_W"] >= 0, f"{name}: invalid friction")
    if result["stick"] == 0:
        require(math.isclose(mobilized, mu, abs_tol=1e-10), f"{name}: incorrect saturated coefficient")
    nodes = records(path / "ring.txt", NODAL, len(ring.nodes), 2)
    return dict(temperature_K=temperature, expected_mu=mu, mobilized_mu=mobilized,
                result=result, tangent_checks=checks), nodes[-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    exe, env = host(args.toolchain)
    plugin = args.plugin.resolve(strict=True)
    digest = sha256(plugin.read_bytes()).hexdigest()
    out = args.out.resolve()
    cases, forces = {}, {}
    for name, test in TESTS.items():
        cases[name], forces[name] = solve(out/name, name, test, exe, env, plugin)
    delta = max(abs(x-y) for a, b in zip(forces["scalar"], forces["constant_table"], strict=True)
                for x, y in zip(a[3:], b[3:], strict=True))
    require(delta < 1e-8, f"Constant table changed nodal reactions by {delta} N")
    require(cases["warm"]["mobilized_mu"] > cases["cool"]["mobilized_mu"], "Missing temperature effect")
    require(sha256(plugin.read_bytes()).hexdigest() == digest, "DLL changed during tests")
    worst = max(c[key] for case in cases.values() for c in case["tangent_checks"]
                for key in ("shear_relative", "normal_relative"))
    report = dict(status="passed", cases=cases, max_tangent_relative=worst,
                  max_constant_table_error_N=delta, plugin_sha256=digest)
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(f"Passed {len(cases)} cases, maximum relative tangent error {worst:g}")


if __name__ == "__main__":
    main()
