"""Build a hash-bound source-only Sport225 Case-4 full-3D structural entry.

Requires a genuinely converged Case-3 source report and matching checkpoint.
No native Case-3 solved state is substituted into the source trajectory.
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
from predict_sport_case0_first4 import _settings  # noqa: E402
from solve_sport_case1_bounded import COUNT, TGM  # noqa: E402
from capture_source_sport_case3_firststep import ENTRY, load_entry  # noqa: E402
from solve_sport_case3_bounded import FIRSTSTEP  # noqa: E402
from sport_case3_checkpoint import load as load_case3  # noqa: E402
from tyres.reconstruction.qsa_automated import prepare_structural_test, structural_settings  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402
from tyres.tools.run_qsa_relaxation import read_checkpoint, write_checkpoint  # noqa: E402


def capture(out: Path, case3_report: Path, case3_checkpoint: Path) -> dict:
    out, case3_report, case3_checkpoint = map(Path, (out, case3_report,
                                                     case3_checkpoint))
    if out.exists():
        raise ValueError("Fresh Case-4 output folder required")
    report = json.loads(case3_report.read_text(encoding="utf-8"))
    before, case3_prepared, _, _, _, entry_manifest, _ = load_entry(ENTRY)
    checkpoint_manifest = json.loads((case3_checkpoint / "manifest.json").read_text())
    source3 = checkpoint_manifest["provenance"]
    if (source3["entry_manifest_sha256"] != sha(ENTRY / "manifest.json") or
            source3["firststep_manifest_sha256"] != sha(FIRSTSTEP / "manifest.json") or
            source3["tgm"] != entry_manifest["provenance"]["tgm_sha256"] or
            source3["executable"] != entry_manifest["provenance"]["executable_sha256"] or
            source3["backend"] not in ("compiled", "compiled_wholemesh_batch",
                                       "compiled_wholemesh_batch_displayfixed") or
            any(sha(ROOT / name) != digest
                for name, digest in source3["source_files"].items()) or
            any(sha(ROOT / "tyres/output/reconstruction/native" / name) != digest
                for name, digest in source3["accelerator_artifacts"].items())):
        raise ValueError("Case-3 source lineage changed")
    terminal, _, history, steps, display, _ = load_case3(
        case3_checkpoint, case3_prepared.state,
        expected_source=source3, count=COUNT)
    metric = completion_metric(terminal.forces, total_mass=before["total_mass"],
                               full_state_count=COUNT, section_count=122,
                               axisymmetric=False)
    if (report.get("schema") != 1 or report.get("kind") != "sport_case3_source_bounded" or
            any(report.get("identity", {}).get(key) != value for key, value in {
                "entry_manifest_sha256": source3["entry_manifest_sha256"],
                "firststep_manifest_sha256": source3["firststep_manifest_sha256"],
                "tgm_sha256": source3["tgm"],
                "executable_sha256": source3["executable"],
                "backend": source3["backend"],
                "accelerator_artifacts": source3["accelerator_artifacts"]}.items()) or
            report.get("checkpoint_manifest_sha256") != sha(case3_checkpoint / "manifest.json") or
            report.get("steps") != steps or
            report.get("global_scheduler_counter") != history.counter or
            report.get("display_counter") != display or
            (source3["backend"] == "compiled_wholemesh_batch_displayfixed" and
             display != 101) or
            report.get("latest") != asdict(metric) or
            not report.get("complete") or not metric.complete or
            steps % 100 != 0 or steps < 100 or
            history.counter != 98000 + steps):
        raise ValueError("Case-3 source checkpoint is not a validated completion")

    model = load_tgm(TGM).require_valid()
    if model.sha256 != source3["tgm"]:
        raise ValueError("Pinned Sport225 TGM/source identity")
    base = _settings(before, before["total_mass"], model.axes)
    condition = dict(gauge_pressure=model.axes["GaugePressure"][0],
                     temperature=model.axes["CarcassTemperature"][0],
                     rotation_squared=model.axes["RotationSquared"][0])
    settings, axisymmetric = structural_settings(
        base, test_index=4, total_mass=before["total_mass"], **condition)
    if axisymmetric:
        raise ValueError("Case 4 must use full 3D structure")
    settings.update(ramp=terminal.ramp, damping=terminal.damping)
    prepared = prepare_structural_test(model, settings, axisymmetric=False)
    state = prepared.state
    torque = (0., before["total_mass"] * 12.5, 0.)
    if (prepared.assembly_inputs["selected_force"] != (0., 0., 0.) or
            prepared.assembly_inputs["selected_torque"] != torque or
            state.step_counter != 0xffffffff or
            state.positions != case3_prepared.state.positions or
            state.masses != case3_prepared.state.masses or
            state.ramp != terminal.ramp or state.damping != terminal.damping or
            any(any(x != 0. for x in row) for row in state.forces + state.velocities)):
        raise ValueError("Fresh full-3D Case-4 structure/load differs")

    provenance = {"case3_checkpoint_manifest_sha256": sha(case3_checkpoint / "manifest.json"),
                  "case3_report_sha256": sha(case3_report),
                  "case3_source_provenance": source3,
                  "tgm_sha256": model.sha256,
                  "executable_sha256": source3["executable"],
                  "test_index": 4, "condition": condition,
                  "entry_policy": "fresh_full3d_structure_zero_pre_step_recomputes_source_only_unverified_native_case4_entry",
                  "settings_sha256": canonical_sha(settings),
                  "capture_script_sha256": sha(Path(__file__))}
    native_dir = ROOT / "tyres/output/reconstruction/sport225-case3-boundary-success-20261205-run1"
    native_setup = json.loads((native_dir / "case4_setup_exit.json").read_text())
    native_before = json.loads((native_dir / "before.json").read_text())
    if (sha(native_dir / "case4_setup_exit.bin") != native_setup["sha256"] or
            native_before["source_sha256"] != source3["executable"] or
            native_before["tgm_sha256"] != source3["tgm"] or
            native_setup["test_id"] != 3 or
            native_setup["step"] != 0xffffffff or
            native_setup["display_counter"] != 101):
        raise ValueError("Pinned native Case-4 setup display evidence changed")
    out.mkdir(parents=True)
    state_path, bulk_path, control_path = (out / name for name in
                                           ("state.json.gz", "bulk.jsonl.gz", "control.json"))
    write_checkpoint(state_path, state, iteration=0,
                     source_sha256=model.sha256,
                     settings_sha256=canonical_sha(provenance),
                     observation_mode="sport_case4_source_entry")
    bulk_cells, tetra_records = write_bulk(bulk_path, state.bulk_groups)
    control = {"schema": 1, "kind": "sport_case4_source_entry_controls",
               "case3_completed_steps": steps,
               "global_scheduler_counter": history.counter,
               "adaptive_history": asdict(history),
               "carried_case3_display_counter": display,
               "observed_native_case4_entry_display_counter": 101,
               "ramp": state.ramp, "damping": state.damping,
               "state_step_counter": state.step_counter,
               "node_count": len(state.positions),
               "bulk_group_cell_counts": [len(group) for group in state.bulk_groups],
               "bulk_cell_count": bulk_cells,
               "tetra_record_count": tetra_records,
               "selected_force_n": prepared.assembly_inputs["selected_force"],
               "selected_torque_nm": torque,
               "pressure_pa": prepared.gas.pressure_pa,
               "carcass_temperature_k": settings["carcass_temperature_k"],
               "axisymmetric": False}
    control_path.write_text(json.dumps(control, indent=2, allow_nan=False) + "\n")
    manifest = {"schema": 1, "kind": "sport_case4_source_entry_checkpoint",
                "provenance": provenance,
                "files": {p.name: sha(p) for p in (state_path, bulk_path, control_path)}}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2,
                                                allow_nan=False) + "\n")
    restored, iteration = read_checkpoint(
        state_path, prepared.state, source_sha256=model.sha256,
        settings_sha256=canonical_sha(provenance),
        observation_mode="sport_case4_source_entry")
    if (iteration != 0 or restored != state or
            validate_bulk(bulk_path, state.bulk_groups) != (bulk_cells, tetra_records)):
        raise ValueError("Case-4 source entry checkpoint readback differs")
    result = {"schema": 1, "kind": "sport_case4_source_entry_report",
              "checkpoint_manifest_sha256": sha(out / "manifest.json"),
              "case3_terminal_error_n": metric.combined_error,
              "case3_terminal_threshold_n": metric.threshold,
              "control": control,
              "scope": "Source-only fresh Case-4 full-3D entry; native Case-4 entry parity unobserved"}
    (out / "report.json").write_text(json.dumps(result, indent=2,
                                               allow_nan=False) + "\n")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--case3-report", type=Path, required=True)
    parser.add_argument("--case3-checkpoint", type=Path, required=True)
    args = parser.parse_args()
    result = capture(args.out, args.case3_report, args.case3_checkpoint)
    print(json.dumps({"manifest_sha256": result["checkpoint_manifest_sha256"],
                      "nodes": result["control"]["node_count"],
                      "bulk_cells": result["control"]["bulk_cell_count"],
                      "scheduler": result["control"]["global_scheduler_counter"]}))


if __name__ == "__main__":
    main()
