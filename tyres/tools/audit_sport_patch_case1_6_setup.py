"""Audit independent one-point structural profile/sweep gates for cases 0..6."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_patch_structural_grid import (
    case_grid_coordinate, prepare_patch_from_profiles)
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.solve_patch_contact_bounded import _records

TGM = ROOT / 'tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm'
GRID = ROOT / 'tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le'


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def packed_sha(values) -> str:
    return hashlib.sha256(struct.pack(f'<{len(values)}d', *values)).hexdigest()


def build(tgm: Path, grid: Path, grid_origin: str) -> dict:
    if grid_origin not in ('source', 'native', 'source_native_seeded'):
        raise ValueError('Explicit grid ancestry required')
    model = load_tgm(tgm).require_valid()
    counts = tuple(len(model.axes[key]) for key in
                   ('GaugePressure', 'CarcassTemperature', 'RotationSquared'))
    if counts != (1, 1, 1):
        raise ValueError('Sport225 one-point grid expected')
    records, kind = _records(grid, counts=counts, nodes=len(model.nodes))
    if kind != 'outer_profiles_only':
        raise ValueError('One source profile record required')
    cases = []
    for case in range(7):
        setup = prepare_patch_from_profiles(records, axis_counts=counts,
            nodes=len(model.nodes), case=case, sections=122,
            normal=(0.0, 1.0, 0.0))
        profile = [value for row in setup['outer_profile'] for value in row]
        heights = setup['plane_heights_m']
        cases.append({'case': case, 'grid_coordinate': case_grid_coordinate(case, counts),
                      'profile_xy_sha256': packed_sha(profile),
                      'plane_heights_sha256': packed_sha(heights),
                      'first_plane_height_m': heights[0],
                      'last_plane_height_m': heights[-1],
                      'nominal_deflection_step_m': setup['nominal_deflection_step_m']})
    equal = all(row['profile_xy_sha256'] == cases[0]['profile_xy_sha256'] and
                row['plane_heights_sha256'] == cases[0]['plane_heights_sha256']
                for row in cases)
    if not equal:
        raise ValueError('One-point case sweeps differ unexpectedly')
    return {'kind': 'sport225_patch_case0_to6_setup_audit',
            'tgm_sha256': sha(tgm), 'grid_sha256': sha(grid),
            'grid_origin': grid_origin, 'producer_sha256': sha(Path(__file__)),
            'setup_source_sha256': sha(ROOT / 'tyres/reconstruction/qsa_patch_structural_grid.py'),
            'axis_counts': counts, 'profile_kind': kind,
            'cases': cases, 'all_seven_profile_and_sweep_bit_identical': equal,
            'contact_tests_solved': False,
            'controller_history_required_for_solve': True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tgm', type=Path, default=TGM)
    parser.add_argument('--grid', type=Path, default=GRID)
    parser.add_argument('--grid-origin', choices=('source', 'native', 'source_native_seeded'),
                        required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Fresh setup audit report required')
    report = build(args.tgm, args.grid, args.grid_origin)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'all_seven_profile_and_sweep_bit_identical':
                          report['all_seven_profile_and_sweep_bit_identical'],
                      'first_plane_height_m': report['cases'][0]['first_plane_height_m'],
                      'last_plane_height_m': report['cases'][0]['last_plane_height_m']}))


if __name__ == '__main__':
    main()
