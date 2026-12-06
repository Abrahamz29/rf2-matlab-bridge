"""Initialize the R1 ring from TGM and an explicit driven-tTool scenario."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'tyres/tools')]
from analyze_r1_linked_wear_motion import load
from compare_r1_initial_ring_constants import source_constants
from compare_r1_linked_ring_frame import state
from compare_r1_linked_ring_coupling import fields
from tyres.reconstruction.runtime_ring_initial_state import initial_ring_state


def source_initial_state(tgm: Path, *, rotation_counter: int,
                         nominal_radius_m=0.325, deflection_m=0.05,
                         longitudinal_velocity_m_s=20.0, slip_ratio=0.5,
                         gauge_pressure_pa=150000.0, temperature_k=298.15):
    constants = source_constants(tgm, gauge_pressure_pa=gauge_pressure_pa,
                                  temperature_k=temperature_k)
    return ring_from_constants(constants, rotation_counter=rotation_counter,
        nominal_radius_m=nominal_radius_m, deflection_m=deflection_m,
        longitudinal_velocity_m_s=longitudinal_velocity_m_s, slip_ratio=slip_ratio)


def ring_from_constants(constants, *, rotation_counter, nominal_radius_m, deflection_m,
                        longitudinal_velocity_m_s, slip_ratio):
    if nominal_radius_m <= 0 or not all(map(math.isfinite, (
            nominal_radius_m, deflection_m, longitudinal_velocity_m_s, slip_ratio))):
        raise ValueError('Finite driven-wheel scene and positive nominal radius required')
    omega = -(longitudinal_velocity_m_s * (1.0 + slip_ratio)) / nominal_radius_m
    sine, cosine = math.sin(0.0), math.cos(0.0)
    orientation = (1.0, 0.0, 0.0, 0.0, cosine, -sine, 0.0, sine, cosine)
    return initial_ring_state(
        mass=constants['mass'], principal_inertia=constants['principal_inertia'],
        position=(0.0, nominal_radius_m - deflection_m, 0.0),
        velocity=(0.0, 0.0, -longitudinal_velocity_m_s), orientation=orientation,
        angular_velocity=(omega, omega * 0.0, omega * 0.0),
        rotation_counter=rotation_counter)


def compare(folder: Path, *, rotation_counter: int | None = None):
    folder = Path(folder)
    manifest = json.loads((folder / 'manifest.json').read_text())
    before = json.loads((folder / 'before.json').read_text())
    _, first = load(folder, 1, 'runtime_enter', manifest['runtime'], manifest['thread'])
    native = state(first['runtime_header'][0xe10:0xf68])
    # Rotation repair has a caller/global initialization phase, independent of
    # physical TGM parameters. The exact native comparison declares that seed.
    counter = native.rotation_counter if rotation_counter is None else rotation_counter
    result = source_initial_state(Path(before['target_tgm']), rotation_counter=counter)
    comparisons = fields(asdict(result), asdict(native))
    return result, dict(capture=str(folder), fields=comparisons,
                        exact_scalars=sum(v['bitwise_equal'] for v in comparisons.values()),
                        total_scalars=len(comparisons), source_state=asdict(result),
                        declared_rotation_counter=counter,
                        rotation_counter_origin=('captured initial repair phase'
                            if rotation_counter is None else 'caller-supplied repair phase'),
                        scene=dict(nominal_radius_m=0.325, deflection_m=0.05,
                                   longitudinal_velocity_m_s=20.0, slip_ratio=0.5,
                                   gauge_pressure_pa=150000.0, temperature_k=298.15),
                        scope='Zero-camber driven-wheel fixture. Mass/inertia from TGM; '
                              'pose/velocity from explicit scene; repair counter is '
                              'separately declared administrative initial state.')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('capture', type=Path)
    p.add_argument('--rotation-counter', type=int)
    p.add_argument('--out', required=True, type=Path)
    a = p.parse_args()
    if a.out.exists():
        p.error('Choose a fresh report path')
    _, report = compare(a.capture, rotation_counter=a.rotation_counter)
    a.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({key: report[key] for key in ('exact_scalars', 'total_scalars',
                                                 'declared_rotation_counter')}, indent=2))
