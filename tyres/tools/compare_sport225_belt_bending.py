"""Rolling A/B of the Sport225 rigid ring and a QSA-derived axial belt shape."""

from __future__ import annotations

import argparse
from bisect import bisect_right
import csv
from dataclasses import dataclass, replace
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import mean
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.gaussian_solver import solve_augmented
from tyres.reconstruction.runtime_r1_prescribed_motion import prescribed_hub_motion
from tyres.reconstruction.runtime_r1_scenario import R1OperatingPoint
from tyres.tools.tyre_test_runtime import _initialize_scene, create_c_adapter
from runtime_r1_engine_v4 import advance

OUTPUT = ROOT / 'tyres/output'
CHECKPOINT_INDEX = OUTPUT / 'reconstruction/sport225-patch-warm-all-actual-v8-manifest-full110-20261205.json'
MODEL = OUTPUT / 'qsa-database-comparison-20261213/native-04-resume/native-calculated-from-275.tgm'
MODEL_SHA256 = '741dd9e1ae50cba89d164d67cde4c22244dc19aa6c00bb57c20af4dcedc7691c'
LIBRARY = OUTPUT / 'ultra-fast-short-release-eight/core/rf2_native_core.dll'
ANGLES_DEG = (-1., -.5, .5, 1.)
BACKEND = 'hybrid_c_sector'
POINT = R1OperatingPoint(nominal_radius_m=.3189474940299988, deflection_m=.014093362599154294,
                        longitudinal_velocity_m_s=10., slip_ratio=.009466997523622511,
                        gauge_pressure_pa=234100., gas_temperature_k=353.15,
                        thermal_enabled=False, wear_enabled=False)


def load_profile():
    index = json.loads(CHECKPOINT_INDEX.read_bytes())
    cases = {}
    for item in index['entries']:
        case = item['case']
        if case not in (0, 7, 8) or item['test'] != 2:
            continue
        report_path = ROOT / item['report']
        report = json.loads(report_path.read_bytes())
        directory = report_path.with_suffix('.checkpoint')
        manifest_bytes = (directory / 'manifest.json').read_bytes()
        payload = (directory / 'state.json.gz').read_bytes()
        if (not report['complete'] or report['combined_error_n'] >= report['threshold_n'] or
                sha256(manifest_bytes).hexdigest() != item['checkpoint_manifest_sha256'] or
                sha256(payload).hexdigest() != json.loads(manifest_bytes)['state_sha256']):
            raise ValueError(f'Unverified QSA input: {report_path}')
        cases[case] = json.loads(gzip.decompress(payload))
    zero, negative, positive = (cases[i] for i in (0, 7, 8))
    force = positive['patch_force'][0]
    if (force <= 0 or zero['patch_force'] != [0., 0.] or
            negative['patch_force'] != [-force, 0.] or positive['patch_force'][1] != 0. or
            any(state['plane_offset'] != zero['plane_offset'] or
                state['source_sha256'] != index['tgm_sha256'] for state in cases.values())):
        raise ValueError('Expected the symmetric side-load pair at one fixed plane height')
    centreline = tuple(s * 2 * 49 + 24 for s in range(122))
    base, minus, plus = (state['positions'] for state in (zero, negative, positive))
    design = [(1., base[i][1], base[i][2]) for i in centreline]
    axial = [(plus[i][0] - minus[i][0]) * .5 for i in centreline]
    equations = [[math.fsum(row[j] * row[k] for row in design) for k in range(3)] +
                 [math.fsum(row[j] * value for row, value in zip(design, axial, strict=True))]
                 for j in range(3)]
    fit = solve_augmented(equations)
    if fit.status:
        raise ValueError('Singular rigid-body fit for the QSA centreline')
    residual = [value - math.fsum(a * b for a, b in zip(row, fit.solution, strict=True))
                for row, value in zip(design, axial, strict=True)]
    outer = [i + 49 for i in centreline]
    z = [(plus[i][2] + minus[i][2]) * .5 for i in outer]
    depth = [zero['plane_offset'] - (plus[i][1] + minus[i][1]) * .5 for i in outer]
    contact = sorted((i for i, d in enumerate(depth) if d > 0.), key=z.__getitem__)

    def edge(inner, outer):
        if not depth[inner] > 0. > depth[outer]:
            raise ValueError('QSA footprint edge must bracket zero penetration')
        fraction = depth[inner] / (depth[inner] - depth[outer])
        return tuple(v[inner] + fraction * (v[outer] - v[inner]) for v in (z, residual))

    left = edge(contact[0], (contact[0] + 1) % 122)
    right = edge(contact[-1], (contact[-1] - 1) % 122)
    points = [left, *((z[i], residual[i]) for i in contact), right]
    span = right[0] - left[0]
    # Subtract the edge chord to isolate the local shape from axial offset/tilt.
    return BeltShape(tuple(x for x, _ in points), tuple(
        (u - (left[1] + (x - left[0]) / span * (right[1] - left[1]))) / force
        for x, u in points), force)


@dataclass(frozen=True)
class BeltShape:
    points: tuple[float, ...]
    compliance: tuple[float, ...]
    qsa_side_force_n: float

    def sample(self, z):
        index = bisect_right(self.points, z) - 1
        if index < 0 or index >= len(self.points) - 1:
            return 0., 0.
        slope = (self.compliance[index + 1] - self.compliance[index]) / (
            self.points[index + 1] - self.points[index])
        return self.compliance[index] + slope * (z - self.points[index]), slope

    def move_bristle_feet(self, geometry, force_n, force_rate_n_s, omega):
        points = list(geometry.projected_points)
        velocities = []
        for j, (x, y, z) in enumerate(geometry.offsets[:2]):
            compliance, slope = self.sample(z)
            shift = force_n * compliance
            convection = omega[0] * y - omega[1] * x
            speed = force_rate_n_s * compliance + force_n * slope * convection
            points[j] = tuple(p + shift * axis for p, axis in zip(
                points[j], geometry.tangent0, strict=True))
            velocities.append(tuple(speed * axis for axis in geometry.tangent0))
        return replace(geometry, projected_points=tuple(points),
                       bristle_velocity_offsets=tuple(velocities))


def run_branch(scene, initial, initial_loads, adapter, shape, angle, steps):
    state = initial
    previous, older = initial_loads
    rows = []
    dt = scene.force.dt
    speed = POINT.longitudinal_velocity_m_s * math.tan(math.radians(angle))
    for n in range(steps):
        hub = prescribed_hub_motion(scene, state.step + 1, dt)
        hub = replace(hub, position=(hub.position[0] + speed * n * dt, *hub.position[1:]),
                      velocity=(speed, *hub.velocity[1:]))
        if shape is None:
            transform = None
        else:
            omega = state.ring.angular_velocity
            force_rate = (previous - older) / dt
            def transform(geometry):
                return shape.move_bristle_feet(geometry, previous, force_rate, omega)
        state, row = advance(scene, state, hub, dt, kernels=adapter,
                             contact_geometry_transform=transform)
        rows.append((row['hub_reaction_force'][0], row['hub_reaction_force'][1],
                     row['hub_reaction_force'][2], row['hub_reaction_torque'][1],
                     row['force'][0], row['torque'][1]))
        older, previous = previous, row['force'][0]
    return state, rows, (previous, older)


CHANNELS = ('hub_lateral_N', 'hub_normal_N', 'hub_longitudinal_N', 'hub_aligning_Nm',
            'contact_lateral_N', 'contact_aligning_Nm')


def averages(rows):
    return dict(zip(CHANNELS, (mean(col) for col in zip(*rows, strict=True)), strict=True))


def compare(model, library, output, revolutions):
    output.mkdir(parents=True, exist_ok=False)
    shape = load_profile()
    library = library.resolve(strict=True)
    adapter = create_c_adapter(BACKEND, library)
    options = dict(calculatedPolicy=dict(cp_boundary_policy=POINT.cp_boundary_policy,
                                        initializer_wear_scale=1., rotation_counter=0),
                   expectedCalculatedSha256=MODEL_SHA256)
    scene, state, _, preparation = _initialize_scene(model.resolve(strict=True), POINT, BACKEND,
                                                     adapter, options, {})
    adapter.bind_scene(scene)
    dt = scene.force.dt
    per_turn = round(math.tau / (abs(scene.hub_initial.angular_velocity[0]) * dt))
    steps = revolutions * per_turn
    report = dict(tgm=str(model), tgm_sha256=MODEL_SHA256, native_library=str(library),
                  native_library_sha256=adapter.sha256, backend=BACKEND, dt_s=dt,
                  steps_per_turn=per_turn, branch_steps=steps, preparation=preparation,
                  slope_input=dict(angles_deg=ANGLES_DEG, spin_control_slip=POINT.slip_ratio,
                                   deflection_m=POINT.deflection_m, speed_m_s=POINT.longitudinal_velocity_m_s,
                                   gauge_pressure_pa=POINT.gauge_pressure_pa, temperature_k=POINT.gas_temperature_k),
                  belt_shape=dict(z_m=shape.points, displacement_per_newton_m=shape.compliance,
                                  qsa_side_force_n=shape.qsa_side_force_n), angles={})
    with adapter.installed():
        initial, warm, loads = run_branch(scene, state, (0., 0.), adapter, None, 0., steps)
        report['straight_warm_mean'] = averages(warm[-per_turn:])
        print(f'Straight run settled at {report["straight_warm_mean"]["hub_normal_N"]:.1f} N', flush=True)
        zero_shape = replace(shape, compliance=(0.,) * len(shape.points))
        normal_end, normal_trace, _ = run_branch(scene, initial, loads, adapter, None, .5, 24)
        zero_end, zero_trace, _ = run_branch(scene, initial, loads, adapter, zero_shape, .5, 24)
        if normal_trace != zero_trace or normal_end != zero_end:
            raise AssertionError('Zero bend must leave the entire carried state and trace unchanged')
        report['zero_shape_parity_steps'] = len(zero_trace)
        with (output / 'trajectories.csv').open('w', encoding='utf-8', newline='') as file:
            writer = csv.writer(file)
            writer.writerow(('angle_deg', 'variant', 'time_after_step_s', *CHANNELS))
            for angle in ANGLES_DEG:
                result = {}
                for label, profile in (('rigid', None), ('belt', shape)):
                    _, trace, _ = run_branch(scene, initial, loads, adapter, profile, angle, steps)
                    if not all(math.isfinite(value) for row in trace for value in row):
                        raise ValueError(f'Nonfinite trajectory at {angle:g} degrees ({label})')
                    writer.writerows((angle, label, (i + 1) * dt, *row) for i, row in enumerate(trace))
                    file.flush()
                    result[label] = dict(final_turn=averages(trace[-per_turn:]),
                                         previous_turn=averages(trace[-2*per_turn:-per_turn]))
                    print(f'{angle:+g} deg {label}: {result[label]["final_turn"]["hub_lateral_N"]:+.3f} N',
                          flush=True)
                report['angles'][str(angle)] = result
    for magnitude in (.5, 1.):
        negative = report['angles'][str(-magnitude)]
        positive = report['angles'][str(magnitude)]
        slopes = {label: (negative[label]['final_turn']['hub_lateral_N'] -
                          positive[label]['final_turn']['hub_lateral_N']) / (2 * math.radians(magnitude))
                  for label in ('rigid', 'belt')}
        report.setdefault('cornering_stiffness_N_rad', {})[str(magnitude)] = slopes
    (output / 'report.json').write_text(json.dumps(report, indent=2, allow_nan=False) + '\n', encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--model', type=Path, default=MODEL)
    parser.add_argument('--native-library', type=Path, default=LIBRARY)
    parser.add_argument('--revolutions', type=int, default=3)
    args = parser.parse_args()
    if args.revolutions < 2:
        parser.error('Use at least two revolutions to compare consecutive windows')
    compare(args.model, args.native_library, args.out, args.revolutions)
