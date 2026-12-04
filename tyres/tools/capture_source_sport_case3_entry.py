"""Build a hash-bound source-only Sport225 Case-3 full-3D structural entry.

Requires a genuinely converged Case-2 source report and its matching
checkpoint. It does not treat the Case-2 native success packet as source state.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_source_sport_case2_entry import canonical_sha, sha, write_bulk, validate_bulk  # noqa: E402
from capture_source_sport_case2_firststep import ENTRY  # noqa: E402
from predict_sport_case0_first4 import _settings  # noqa: E402
from solve_sport_case1_bounded import ACTIVE, COUNT, TGM  # noqa: E402
from solve_sport_case2_bounded import FIRSTSTEP, _start as case2_start  # noqa: E402
from sport_case2_checkpoint import load as load_case2  # noqa: E402
from tyres.reconstruction.qsa_automated import prepare_structural_test, structural_settings  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402
from tyres.tools.run_qsa_relaxation import read_checkpoint, write_checkpoint  # noqa: E402


def capture(out: Path, case2_report: Path, case2_checkpoint: Path) -> dict:
    out, case2_report, case2_checkpoint = map(Path, (out, case2_report,
                                                     case2_checkpoint))
    if out.exists():
        raise ValueError("Fresh Case-3 output folder required")
    before, case2_prepared, _, _, _, _, source2, _ = case2_start(ENTRY, FIRSTSTEP)
    terminal, _, history, steps, display, _ = load_case2(
        case2_checkpoint, case2_prepared.state,
        expected_source=source2, count=COUNT)
    report = json.loads(case2_report.read_text(encoding="utf-8"))
    metric = completion_metric(terminal.forces[:ACTIVE], total_mass=before["total_mass"],
                               full_state_count=COUNT, section_count=122,
                               axisymmetric=True)
    if (report.get("schema") != 1 or report.get("kind") != "sport_case2_source_bounded" or
            report.get("identity") != {
                "entry_manifest_sha256": source2["entry_manifest_sha256"],
                "firststep_manifest_sha256": source2["firststep_manifest_sha256"],
                "tgm_sha256": source2["tgm"],
                "executable_sha256": source2["executable"]} or
            report.get("checkpoint_manifest_sha256") != sha(case2_checkpoint / "manifest.json") or
            report.get("steps") != steps or
            report.get("global_scheduler_counter") != history.counter or
            report.get("display_counter") != display or
            report.get("latest") != asdict(metric) or
            not report.get("complete") or not metric.complete or
            steps % 1000 != 0 or steps < 1000 or
            history.counter != 68000 + steps):
        raise ValueError("Case-2 source checkpoint is not a validated completion")

    model = load_tgm(TGM).require_valid()
    if model.sha256 != source2["tgm"]:
        raise ValueError("Pinned Sport225 TGM/source identity")
    base = _settings(before, before["total_mass"], model.axes)
    condition = dict(gauge_pressure=model.axes["GaugePressure"][0],
                     temperature=model.axes["CarcassTemperature"][0],
                     rotation_squared=model.axes["RotationSquared"][0])
    settings, axisymmetric = structural_settings(
        base, test_index=3, total_mass=before["total_mass"], **condition)
    if axisymmetric:
        raise ValueError("Case 3 must use full 3D structure")
    settings.update(ramp=terminal.ramp, damping=terminal.damping)
    prepared = prepare_structural_test(model, settings, axisymmetric=False)
    state = prepared.state
    force = (0., before["total_mass"] * 40., 0.)
    if (prepared.assembly_inputs["selected_force"] != force or
            prepared.assembly_inputs["selected_torque"] != (0., 0., 0.) or
            state.step_counter != 0xffffffff or
            state.positions != case2_prepared.state.positions or
            state.masses != case2_prepared.state.masses or
            state.ramp != terminal.ramp or state.damping != terminal.damping or
            any(any(x != 0. for x in row) for row in state.forces + state.velocities)):
        raise ValueError("Fresh full-3D Case-3 structure/load differs")

    provenance = {"case2_checkpoint_manifest_sha256": sha(case2_checkpoint / "manifest.json"),
                  "case2_report_sha256": sha(case2_report),
                  "case2_source_provenance": source2,
                  "tgm_sha256": model.sha256,
                  "executable_sha256": source2["executable"],
                  "test_index": 3, "condition": condition,
                  "entry_policy": "fresh_full3d_structure_zero_pre_step_recomputes_source_only",
                  "settings_sha256": canonical_sha(settings),
                  "capture_script_sha256": sha(Path(__file__))}
    out.mkdir(parents=True)
    state_path, bulk_path, control_path = (out / name for name in
                                           ("state.json.gz", "bulk.jsonl.gz", "control.json"))
    write_checkpoint(state_path, state, iteration=0,
                     source_sha256=model.sha256,
                     settings_sha256=canonical_sha(provenance),
                     observation_mode="sport_case3_source_entry")
    bulk_cells, tetra_records = write_bulk(bulk_path, state.bulk_groups)
    control = {"schema": 1, "kind": "sport_case3_source_entry_controls",
               "case2_completed_steps": steps,
               "global_scheduler_counter": history.counter,
               "adaptive_history": asdict(history),
               "carried_case2_display_counter": display,
               "observed_native_case3_entry_display_counter": None,
               "ramp": state.ramp, "damping": state.damping,
               "state_step_counter": state.step_counter,
               "node_count": len(state.positions),
               "bulk_group_cell_counts": [len(group) for group in state.bulk_groups],
               "bulk_cell_count": bulk_cells,
               "tetra_record_count": tetra_records,
               "selected_force_n": force,
               "selected_torque_nm": prepared.assembly_inputs["selected_torque"],
               "pressure_pa": prepared.gas.pressure_pa,
               "carcass_temperature_k": settings["carcass_temperature_k"],
               "axisymmetric": False}
    control_path.write_text(json.dumps(control, indent=2, allow_nan=False) + "\n")
    manifest = {"schema": 1, "kind": "sport_case3_source_entry_checkpoint",
                "provenance": provenance,
                "files": {p.name: sha(p) for p in (state_path, bulk_path, control_path)}}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2,
                                                allow_nan=False) + "\n")
    restored, iteration = read_checkpoint(
        state_path, prepared.state, source_sha256=model.sha256,
        settings_sha256=canonical_sha(provenance),
        observation_mode="sport_case3_source_entry")
    if (iteration != 0 or restored != state or
            validate_bulk(bulk_path, state.bulk_groups) != (bulk_cells, tetra_records)):
        raise ValueError("Case-3 source entry checkpoint readback differs")
    result = {"schema": 1, "kind": "sport_case3_source_entry_report",
              "checkpoint_manifest_sha256": sha(out / "manifest.json"),
              "case2_terminal_error_n": metric.combined_error,
              "case2_terminal_threshold_n": metric.threshold,
              "control": control,
              "scope": "Source-only fresh Case-3 full-3D entry; native Case-3 entry parity unobserved"}
    (out / "report.json").write_text(json.dumps(result, indent=2,
                                               allow_nan=False) + "\n")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--case2-report", type=Path, required=True)
    parser.add_argument("--case2-checkpoint", type=Path, required=True)
    args = parser.parse_args()
    result = capture(args.out, args.case2_report, args.case2_checkpoint)
    print(json.dumps({"manifest_sha256": result["checkpoint_manifest_sha256"],
                      "nodes": result["control"]["node_count"],
                      "bulk_cells": result["control"]["bulk_cell_count"],
                      "scheduler": result["control"]["global_scheduler_counter"]}))


if __name__ == "__main__":
    main()
