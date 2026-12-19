"""M5. Check both subinterval directions against a four-facet flat rolling strip."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from check_laminate import host
from check_platform import records, require, run
from check_rolling_contact import CASES, DEPTH, H, KN, KT, MU, N, NODAL, R, WIDTH
from check_rolling_tangent import TESTS, build, markers


def reference(ring, inputs, n, m, mu):
    """Uniform pressure and slip speed give a linear bristle ramp up to mu*p."""
    omega, road, depth = inputs
    expected = [[0.0]*3 for _ in ring.nodes]
    sign = 1 if omega > 0 else -1
    velocity = (-road[0], R*omega - road[1])
    speed = math.hypot(*velocity)
    pressure = KN * max(0, depth)
    cap = mu * pressure
    duration = 4*H / abs(omega)
    area = 4*WIDTH * (2*R * math.sin(H/2))
    count = 8*n  # longitudinal samples, each integrated across both lanes
    # The first sample of the adjoining sloping facet must still be clear.
    low = (1-1/math.sqrt(3))/2
    require(R*(1-math.cos(3*H))*low/n > depth, "Strip no longer exactly four facets wide")
    sliding = 0
    yaw, power = 0.0, 0.0
    for q in range(count if pressure else 0):
        trial = KT * speed * duration * (q+1)/count
        shear = min(trial, cap)
        if trial > cap:
            sliding += 2*m
            plastic_rate = min(speed, (trial-cap)*count/(KT*duration))
            power += shear*plastic_rate*area/count
        force = [-shear*v/speed*area/count for v in velocity] + [pressure*area/count]
        # Two Gauss locations in each subinterval. Integrate the symmetric
        # transverse direction analytically, sharing the load equally.
        face, within = divmod(q, 2*n)
        fraction = (within//2 + (low if within % 2 == 0 else 1-low))/n
        y = sign*R*H*(face - 2 + fraction)
        yaw -= y*force[0]
        start = N//2 + sign*(face - 2)
        for i, weight in ((start, 1-fraction), (start+sign, fraction)):
            for side in (0, 1):
                node = ring.node_id(i, side, 1)
                for d in range(3):
                    expected[node-1][d] += 0.5*weight*force[d]
    fx, fy, fz = (math.fsum(row[d] for row in expected) for d in range(3))
    return dict(Fx=fx, Fy=fy, Fz=fz, Mx=R*fy, My=-R*fx, Mz=yaw, area0=area if pressure else 0,
                stick=2*m*count-sliding if pressure else 0, slip=sliding, dissipation_W=power,
                max_penetration=max(0, depth)), expected


def solve(path, n, m, inputs, tabulated, exe, env, plugin, baseline):
    temperature, _, mu, _ = TESTS["warm"] if tabulated else (320, None, MU, 0)
    root, ring = build("warm" if tabulated else "scalar", temperature, inputs)
    if n is not None:
        ET.SubElement(root.find("Contact/contact"), "angular_subdivisions").text = str(n)
    if m > 1:
        ET.SubElement(root.find("Contact/contact"), "profile_subdivisions").text = str(m)
    expected, nodal = reference(ring, inputs, n or 1, m, mu)
    text = run(path, root, exe, env, plugin)
    _, init, active = text.partition("TYRE_ALE_INIT")
    require(init, "Missing rolling solver")
    result = markers(active, "CONTACT_RESIDUAL")[-1]
    for key, target in expected.items():
        require(math.isclose(result[key], target, rel_tol=1e-7, abs_tol=1e-8),
                f"{path.name}: {key}={result[key]}, expected {target}")
    maximum = 0.0
    if expected["area0"] > 0:
        checks = markers(active, "TANGENT_CHECK")
        for check in checks:
            require(check["same_counts"] == 1, "Contact set changed during finite difference")
            for key in ("normal_relative", "shear_relative"):
                require(0 <= check[key] < 1e-6, f"{path.name}: tangent mismatch {check}")
                maximum = max(maximum, check[key])
    state = records(path / "ring.txt", NODAL, len(ring.nodes), 2)[-1]
    if baseline is None:
        require(expected["area0"] == 0, "Reaction baseline must have no contact")
        baseline = state
    error = max(abs(row[d+3] - ref[d+3] - f[d]) for d in range(3)
                for row, ref, f in zip(state, baseline, nodal, strict=True))
    require(error < 1e-6, f"{path.name}: nodal reaction mismatch {error} N")
    return dict(observed=result, expected=expected, max_tangent_relative=maximum,
                max_nodal_error_N=error), baseline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", type=Path, required=True)
    parser.add_argument("--plugin", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    exe, env = host(args.toolchain)
    plugin = args.plugin.resolve(strict=True)
    digest = sha256(plugin.read_bytes()).hexdigest()
    tests = [("clear", None, 1, CASES["clear"], False), ("default", None, 1, CASES["stick"], False)]
    tests.extend((f"stick_{n}", n, 1, CASES["stick"], False) for n in (1, 2, 4))
    tests.extend((("partial", 8, 1, CASES["partial"], False),
                  ("reverse_table", 3, 1, (-20, (-0.24, -1.68), DEPTH), True),
                  ("profile_only", None, 4, CASES["stick"], False),
                  ("both_partial", 8, 3, CASES["partial"], False),
                  ("both_reverse_table", 3, 2, (-20, (-0.24, -1.68), DEPTH), True)))
    cases, baseline = {}, None
    for name, n, m, inputs, table in tests:
        cases[name], baseline = solve(args.out/name, n, m, inputs, table, exe, env, plugin, baseline)
    require(cases["default"]["observed"] == cases["stick_1"]["observed"], "Changed default")
    # The existing return map samples elastic slip at the end of each weighted
    # material interval. For pure stick this is a right sum of a linear ramp.
    omega, road, _ = CASES["stick"]
    speed = abs(R*omega - road[1])
    exact_mean = KT * speed * (4*H/omega) / 2
    bias = {}
    for n in (1, 2, 4):
        row = cases[f"stick_{n}"]["observed"]
        bias[n] = abs(row["Fy"])/row["area0"]/exact_mean - 1
        require(math.isclose(bias[n], 1/(8*n), abs_tol=1e-10), "Unexpected stick integration error")
    require(digest == sha256(plugin.read_bytes()).hexdigest(), "DLL changed during tests")
    report = dict(status="passed", cases=cases, relative_stick_bias=bias, plugin_sha256=digest)
    (args.out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(f"Passed {len(cases)} contact integration cases, relative stick bias {bias}")


if __name__ == "__main__":
    main()
