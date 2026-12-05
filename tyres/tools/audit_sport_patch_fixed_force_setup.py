"""Audit the static fixed-force/automatic-width route for Patch cases 7..10.

This is a source computation from TGM, a supplied structural profile grid and
inherited controls. It does not assert native dynamic parity for those cases.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.qsa_feedback import feedback_prepare
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_initial_forces import (
    distribution_reciprocals, initial_forces, selection_descriptor,
)
from tyres.reconstruction.qsa_patch_source_setup import patch_source_settings
from tyres.reconstruction.qsa_patch_force_defaults_v2 import patch_test_forces_v2
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.solve_patch_contact_bounded import _records

TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"
GRID = ROOT / "tyres/output/reconstruction/sport225-case0-source-patch-profile-20261205.f64le"
CONTROLS = ROOT / "tyres/output/reconstruction/sport225-patch-case0-test1-entry-20261205/controls.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(tgm: Path, grid: Path, controls: Path) -> dict:
    model = load_tgm(tgm).require_valid()
    axes = tuple(model.axes[key] for key in
                 ("GaugePressure", "CarcassTemperature", "RotationSquared"))
    geometry = geometry_from_tgm(model)
    geometry_y = tuple(point.outer[1] for point in geometry)
    sections = next(int(float(field.raw_value))
                    for section in model.sections if section.name == "QuasiStaticAnalysis"
                    for field in section.assignments if field.key == "NumSections")
    records, kind = _records(grid, counts=tuple(map(len, axes)), nodes=len(geometry))
    base = json.loads(controls.read_text())
    base["patch_case_target_offsets"] = patch_test_forces_v2(model)
    rows = []
    for case in range(7, 11):
        for test in (0, 9):
            settings, sweep = patch_source_settings(
                base, axes=axes, structural_records=records, nodes=len(geometry),
                sections=sections, case=case, test=test, normal=(0.0, 1.0, 0.0))
            prepared = prepare_source_state(model, settings, axisymmetric=False)
            state = prepared.state
            zeros = ((0.0, 0.0, 0.0),) * len(state.positions)
            state = replace(state, forces=zeros, velocities=zeros)
            feedback = feedback_prepare(
                state.positions, state.velocities, state.masses,
                geometry_y, layers=2, sections=sections,
                target_x=settings["target_x"], target_z=settings["target_z"],
                patch_force=tuple(settings["patch_force"]),
                width_parameter=settings["width_parameter"],
                plane_offset=settings["plane_offset"])
            selection = selection_descriptor(
                geometry_y, feedback.width_parameter)
            reciprocal = distribution_reciprocals(
                state.positions, state.masses,
                geometry_y, layers=2, sections=sections,
                selection=selection)
            forces = initial_forces(
                state.positions, state.masses,
                geometry_y, layers=2, sections=sections,
                selection=selection, reciprocals=reciprocal,
                angular_speed=settings["angular_speed_rad_s"],
                rotational_blend=settings["rotational_blend"],
                patch_force=feedback.patch_force)
            total = tuple(sum(vector[axis] for vector in forces) for axis in (0, 2))
            if (not feedback.automatic_width or
                    feedback.patch_force != tuple(settings["patch_force"]) or
                    not -sections * 0.25 <= feedback.width_parameter <= -2.0 or
                    any(abs(total[i] - feedback.patch_force[i]) > 1e-8
                        for i in range(2))):
                raise AssertionError(f"Fixed-force route failed for case {case}, test {test}")
            rows.append({
                "case": case, "test": test,
                "input_patch_force_xz_n": settings["patch_force"],
                "feedback_patch_force_xz_n": feedback.patch_force,
                "feedback_automatic_width": feedback.automatic_width,
                "width_parameter": feedback.width_parameter,
                "central_radius_m": feedback.central_radius,
                "acos_argument": feedback.angle_argument,
                "selection_edge": selection.edge,
                "selection_edge_fraction": selection.edge_fraction,
                "distributed_total_xz_n": total,
                "distribution_error_xz_n": tuple(total[i] - feedback.patch_force[i]
                                                 for i in range(2)),
                "plane_offset_m": settings["plane_offset"],
                "grid_kind": kind,
            })
    return {"scope": "static source route through 991540/991460/987ac0; no native case 7..10 packet comparison",
            "input_origin": {"tgm": "source", "grid": "source profile with native ancestry",
                             "inherited_controls": "native-seeded source handoff"},
            "input_sha256": {"tgm": sha(tgm), "grid": sha(grid), "controls": sha(controls)},
            "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tgm", type=Path, default=TGM)
    parser.add_argument("--grid", type=Path, default=GRID)
    parser.add_argument("--controls", type=Path, default=CONTROLS)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = audit(args.tgm, args.grid, args.controls)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result["rows"], indent=2))


if __name__ == "__main__":
    main()
