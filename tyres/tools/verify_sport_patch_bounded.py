"""Verify source Patch contact first step and split resume at native Case5."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from build_sport225_onepoint_legacy import AXES  # noqa: E402
from compare_sport_case5_start_to512 import _globals  # noqa: E402
from compare_sport_patch_first_force import _phase, _vectors  # noqa: E402
from compare_sport_patch_raw_to_processed import _spans  # noqa: E402
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test  # noqa: E402
from tyres.reconstruction.qsa_patch_contact_solver import advance_patch_contact  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402
from tyres.tools.patch_contact_checkpoint import save, load  # noqa: E402

MATRIX = ROOT / "tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130"
FIRST = ROOT / "tyres/output/reconstruction/sport225-patch-step-20261130-41896"
TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _same_state(a, b) -> bool:
    return (a.positions == b.positions and a.velocities == b.velocities and
            a.forces == b.forces and a.masses == b.masses and
            a.ramp == b.ramp and a.damping == b.damping and
            a.step_counter == b.step_counter and
            tuple(t.rotation for group in a.bulk_groups for cell in group
                  for t in cell.tetra_records) ==
            tuple(t.rotation for group in b.bulk_groups for cell in group
                  for t in cell.tetra_records))


def verify(checkpoint: Path) -> dict:
    matrix_meta = json.loads((MATRIX / "matrix-ranges.json").read_text())
    matrix_packet = (MATRIX / "matrix.bin").read_bytes()
    record = struct.unpack("<220d", _spans(matrix_meta, matrix_packet)["lookup_record"])
    before = json.loads((FIRST / "before.json").read_text())
    manifest = json.loads((FIRST / "manifest.json").read_text())
    phases = json.loads((FIRST / "observation.json").read_text())["phases"]
    entry = _phase(FIRST, "step_entry", before, manifest, phases[0])[1]
    force_exit = _phase(FIRST, "force_exit", before, manifest, phases[3])[1]
    inherited = json.loads((FIRST / "source-start-first-force.json").read_text())[
        "controls"]
    prepared, settings, _ = prepare_patch_source_test(
        load_tgm(TGM).require_valid(), inherited,
        axes=tuple((AXES[key],) for key in
                   ("GaugePressure", "CarcassTemperature", "RotationSquared")),
        structural_records=(record,), case=0, test=0, normal=(0.0, 1.0, 0.0))
    history = _globals(entry["scheduler_globals"])
    params = dict(assembly_inputs=prepared.assembly_inputs, gas=prepared.gas,
                  step_factor=settings["step_factor"],
                  time_scale_s=settings["time_scale_s"],
                  goal_load_n=settings["goal_load_n"],
                  deadline_seconds=120.0)
    direct = advance_patch_contact(
        prepared.state, prepared.plane_magnitudes, history,
        steps_done=0, step_limit=2, **params)
    one = advance_patch_contact(
        prepared.state, prepared.plane_magnitudes, history,
        steps_done=0, step_limit=1, **params)
    source_files = ("tyres/reconstruction/qsa_patch_source_setup.py",
                    "tyres/reconstruction/qsa_patch_structural_grid.py",
                    "tyres/reconstruction/qsa_patch_plane_prepare.py",
                    "tyres/reconstruction/qsa_patch_contact_solver.py",
                    "tyres/tools/patch_contact_checkpoint.py")
    provenance = {"tgm_sha256": sha(TGM),
                  "matrix_packet_sha256": hashlib.sha256(matrix_packet).hexdigest(),
                  "inherited_control_report_sha256": sha(
                      FIRST / "source-start-first-force.json"),
                  "source_files": {path: sha(ROOT / path) for path in source_files}}
    save(checkpoint, one, provenance=provenance)
    state, contact, resumed_history, steps = load(
        checkpoint, prepared.state, expected_provenance=provenance)
    resumed = advance_patch_contact(
        state, contact, resumed_history, steps_done=steps, step_limit=2,
        **params)
    native_force = _vectors(force_exit["states"], 0)
    exact_force = sum(struct.pack("<d", x) == struct.pack("<d", y)
                      for a, b in zip(one.state.forces, native_force)
                      for x, y in zip(a, b))
    return {"input_provenance": "TGM + native solved structural record + native inherited Case4 controller/history",
            "one_step_force_bitwise_equal": exact_force,
            "one_step_force_total": len(native_force) * 3,
            "split_resume_state_equal": _same_state(direct.state, resumed.state),
            "split_resume_contact_equal": direct.contact == resumed.contact,
            "split_resume_history_equal": direct.history == resumed.history,
            "direct_steps": direct.steps, "resumed_steps": resumed.steps,
            "checkpoint_manifest_sha256": sha(checkpoint / "manifest.json"),
            "contact_trajectory_converged": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.checkpoint.exists() or args.out.exists():
        parser.error("Fresh checkpoint and output paths required")
    report = verify(args.checkpoint)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
