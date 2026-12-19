"""M5. Check the global and road-frame hub wrench on a prescribed flat strip."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from check_laminate import host
from check_platform import DT, records, require, run
from check_rolling_contact import DEPTH, H, KN, KT, MU, N, NODAL, R, WIDTH
from check_rolling_tangent import build, markers


OMEGA = 20  # rad/s about +X, surface moves at 2 m/s along +Y
WRENCH = ("Fx", "Fy", "Fz", "Mx", "My", "Mz")
GAUSS = (0.5 - 0.5/math.sqrt(3), 0.5 + 0.5/math.sqrt(3))
# Plane rotation about +Y [deg], prescribed road velocity along its local
# lateral and longitudinal axes [m/s], penetration at the strip centre [m].
CASES = {
    "clear": (0, (0, 2), -DEPTH),
    "lateral_pos": (0, (0.08, 2), DEPTH),
    "lateral_neg": (0, (-0.08, 2), DEPTH),
    "camber_pos": (1, (0, 2), DEPTH),
    "camber_neg": (-1, (0, 2), DEPTH),
    "combined_pos": (1, (0.08, 1.94), DEPTH),
    "combined_neg": (-1, (-0.08, 1.94), DEPTH),
    "edge_pos": (3, (0.08, 1.94), DEPTH),
    "edge_neg": (-3, (-0.08, 1.94), DEPTH),
}


def rotate(angle, vector):
    """Active rotation about global +Y. Use -angle for projection onto the road."""
    x, y, z = vector
    c, s = math.cos(angle), math.sin(angle)
    return c*x + s*z, y, c*z - s*x


def deck(angle, road, depth):
    root, ring = build("scalar", 320, (OMEGA, road, depth))
    # Rotate only the plate about (0,0,-R), keeping centre penetration fixed.
    for node in root.findall("Mesh/Nodes/node"):
        if int(node.get("id")) > len(ring.nodes):
            x, y, z = map(float, node.text.split(","))
            u, v, w = rotate(angle, (x, y, z+R))
            node.text = f"{u},{v},{w-R}"
    return root, ring


def reference(ring, angle, road, depth, profile_parts):
    """Solve each longitudinal lane in the road frame at constant local pressure.

    The centre four QUAD4 facets have y=R*theta and z=-R. Each lane carries
    a linear shear ramp capped at mu*p. Adjacent ramps stay clear. Integrate
    moments about the hub with the current position, forces with reference area.
    """
    dt = H/(2*OMEGA)
    area = WIDTH * 2*R * math.sin(H/2) / (4*profile_parts)
    vx, vy = road[0], road[1] - R*OMEGA
    speed = math.hypot(vx, vy)
    nodal = [[0.0]*3 for _ in ring.nodes]
    forces, moments = [], []
    slip = 0
    loss = maximum = 0.0
    transverse_points = ((part + point)/profile_parts for part in range(profile_parts) for point in GAUSS)
    for t in transverse_points:
        x = WIDTH*(t-0.5)
        penetration = depth - x*math.sin(angle)
        if penetration <= 0:
            continue
        maximum = max(maximum, penetration)
        normal = KN*penetration*area
        limit = MU*normal
        for q in range(8):
            sector = N//2 - 2 + q//2
            u = GAUSS[q % 2]
            y = R*H*(q//2 - 2 + u)
            tx = KT * area * dt * (q+1) * speed
            shear = min(limit, tx)
            factor = shear/speed if speed else 0
            a, b = factor*vx, factor*vy
            forces.append((a, b, normal))
            # Position components in the rotated basis, still measured from
            # the hub. The normal force alone also contributes to My.
            xr, _, zr = rotate(-angle, (x, y, -R))
            moments.append((y*normal - zr*b, zr*a - xr*normal, xr*b - y*a))
            if tx > limit:
                slip += 1
                loss += shear*min(speed, (tx-limit)/(KT*area*dt))
            global_force = rotate(angle, forces[-1])
            for i, wi in enumerate((1-u, u)):
                for j, wj in enumerate((1-t, t)):
                    node = ring.node_id(sector+i, j, 1)
                    for d, value in enumerate(global_force):
                        nodal[node-1][d] += value*wi*wj
    force, moment = totals(forces), totals(moments)
    expected = dict(zip(WRENCH, rotate(angle, force) + rotate(angle, moment), strict=True))
    expected.update(area0=area*len(forces), max_penetration=maximum, stick=len(forces)-slip,
                    slip=slip, dissipation_W=loss, time=2*DT)
    return expected, force + moment, nodal


def totals(rows):
    return tuple(math.fsum(row[i] for row in rows) for i in range(3))


def reconstruct(ring, state, clear, expected):
    """Isolate applied forces by differencing identical constraints with no road load."""
    forces, moments = [], []
    error = 0.0
    for xyz, row, base, target in zip(ring.nodes, state, clear, expected, strict=True):
        x, y, z = (xyz[i] + row[i] for i in range(3))
        fx, fy, fz = (row[3+i] - base[3+i] for i in range(3))
        error = max(error, math.dist((fx, fy, fz), target))
        forces.append((fx, fy, fz))
        moments.append((y*fz - z*fy, z*fx - x*fz, x*fy - y*fx))
    return totals(forces) + totals(moments), error


def solve(path, args, exe, env, plugin, clear, profile_parts=1):
    degrees, road, depth = args
    angle = math.radians(degrees)
    root, ring = deck(angle, road, depth)
    if profile_parts > 1:
        ET.SubElement(root.find("Contact/contact"), "profile_subdivisions").text = str(profile_parts)
    expected, local, nodal = reference(ring, angle, road, depth, profile_parts)
    log = run(path, root, exe, env, plugin)
    _, init, active = log.partition("TYRE_ALE_INIT")
    require(init and "TYRE_ALE_SPIN_ACTIVE" in active, "Missing steady rolling step")
    result = markers(active, "CONTACT_RESIDUAL")[-1]
    for key, value in expected.items():
        require(math.isclose(result[key], value, rel_tol=1e-7, abs_tol=1e-8),
                f"{path.name}: {key}={result[key]}, expected {value}")
    checks = markers(active, "TANGENT_CHECK") if depth > 0 else []
    for check in checks:
        require(check["same_counts"] == 1 and
                all(0 <= check[key] < 1e-6 for key in ("normal_relative", "shear_relative")),
                f"{path.name}: contact tangent mismatch {check}")
    state = records(path / "ring.txt", NODAL, len(ring.nodes), 2)[-1]
    if clear is None:
        require(result["area0"] == 0, "Reaction baseline must be clear of the road")
        clear = state
    loads, error = reconstruct(ring, state, clear, nodal)
    require(error < 1e-6, f"{path.name}: nodal force error {error} N")
    projected = rotate(-angle, loads[:3]) + rotate(-angle, loads[3:])
    for i, key in enumerate(WRENCH):
        require(abs(loads[i]-result[key]) < 1e-7 and abs(projected[i]-local[i]) < 1e-7,
                f"{path.name}: inconsistent {key} reconstructed from reactions")
    return dict(angle_deg=degrees, road_m_s=road, result=result, expected=expected,
                from_reactions=dict(zip(WRENCH, loads)), road_frame=dict(zip(WRENCH, projected)),
                max_nodal_error_N=error, tangent_checks=checks), clear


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
    clear, cases = None, {}
    for name, inputs in CASES.items():
        cases[name], clear = solve(out/name, inputs, exe, env, plugin, clear)
    for sign in ("pos", "neg"):
        name = f"edge_profile_{sign}"
        cases[name], _ = solve(out/name, CASES[f"edge_{sign}"], exe, env, plugin, clear, profile_parts=4)
        expected = cases[name]["expected"]
        require(0 < expected["stick"] + expected["slip"] < 64, "The refined contact must span a partial width")
    for name in ("lateral", "camber", "combined", "edge", "edge_profile"):
        pos, neg = (cases[name + suffix]["result"] for suffix in ("_pos", "_neg"))
        for key in WRENCH:
            sign = -1 if key in ("Fx", "My", "Mz") else 1
            require(abs(pos[key] - sign*neg[key]) < 1e-7, f"{name}: broken {key} reflection")
    require(sha256(plugin.read_bytes()).hexdigest() == digest, "DLL changed during tests")
    errors = {}
    for key in WRENCH:
        peak = max(abs(c["expected"][key]) for c in cases.values())
        require(peak > 1e-6, f"No signal for {key}")
        errors[key] = 100*max(abs(c["result"][key]-c["expected"][key]) for c in cases.values())/peak
    report = dict(status="passed", cases=cases, max_error_pct_of_peak=errors, plugin_sha256=digest)
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(f"Passed {len(cases)} cases, maximum error {max(errors.values()):g}% of component peak")


if __name__ == "__main__":
    main()
