"""Build a hash-bound, source-only Sport225 Case-2 structural entry."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from predict_sport_case0_first4 import _settings  # noqa: E402
from solve_sport_case1_bounded import (  # noqa: E402
    _source_start, BEFORE_SHA, COUNT, ACTIVE, SECTIONS, TGM,
)
from sport_case1_checkpoint import load as load_case1  # noqa: E402
from tyres.reconstruction.qsa_automated import (  # noqa: E402
    prepare_structural_test, structural_settings,
)
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402
from tyres.tools.run_qsa_relaxation import read_checkpoint, write_checkpoint  # noqa: E402

CASE1 = ROOT / "tyres/output/reconstruction/sport225-case1-counter22-to-success-20261201/segment-11-target-48000.checkpoint"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode()).hexdigest()


def write_bulk(path: Path, groups: tuple) -> tuple[int, int]:
    cells = tetra = 0
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        for group_index, group in enumerate(groups):
            for index, cell in enumerate(group):
                stream.write(json.dumps({"group": group_index, "index": index,
                                         "cell": asdict(cell)}, separators=(",", ":"),
                                        allow_nan=False) + "\n")
                cells += 1
                tetra += len(cell.tetra_records)
    return cells, tetra


def validate_bulk(path: Path, groups: tuple) -> tuple[int, int]:
    cells = tetra = 0
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        for group_index, group in enumerate(groups):
            for index, cell in enumerate(group):
                row = json.loads(stream.readline())
                if (row.get("group") != group_index or row.get("index") != index or
                        row.get("cell") != json.loads(json.dumps(asdict(cell)))):
                    raise ValueError(f"Case-2 bulk cell {group_index}:{index} differs")
                cells += 1
                tetra += len(cell.tetra_records)
        if stream.readline():
            raise ValueError("Case-2 bulk file has excess cells")
    return cells, tetra


def capture(out: Path, case1: Path = CASE1) -> dict:
    if out.exists():
        raise ValueError("Fresh output folder required")
    before, case1_prepared, _, _, _, source1, _ = _source_start(0)
    terminal, _, history, steps, display, _ = load_case1(
        case1, case1_prepared.state, expected_source=source1, count=COUNT)
    metric = completion_metric(terminal.forces[:ACTIVE], total_mass=before["total_mass"],
                               full_state_count=COUNT, section_count=SECTIONS,
                               axisymmetric=True)
    case1_report = case1.with_suffix(".json")
    prior_report = json.loads(case1_report.read_text(encoding="utf-8"))
    if (steps != 48000 or not metric.complete or history.counter != 68000 or
            display != 69 or not prior_report["complete"] or
            prior_report["steps"] != steps or
            prior_report["latest"]["combined_error"] != metric.combined_error or
            prior_report["checkpoint_manifest_sha256"] != sha(case1 / "manifest.json")):
        raise ValueError("Case-1 terminal checkpoint/report not validated")
    model = load_tgm(TGM).require_valid()
    if model.sha256 != source1["tgm"] or source1["native_snapshot"] != BEFORE_SHA:
        raise ValueError("Pinned Sport225 TGM/source identity changed")
    base = _settings(before, before["total_mass"], model.axes)
    condition = dict(gauge_pressure=model.axes["GaugePressure"][0],
                     temperature=model.axes["CarcassTemperature"][0],
                     rotation_squared=model.axes["RotationSquared"][0])
    settings, axisymmetric = structural_settings(
        base, test_index=2, total_mass=before["total_mass"], **condition)
    if not axisymmetric:
        raise ValueError("Case 2 must be axisymmetric")
    settings.update(ramp=terminal.ramp, damping=terminal.damping)
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    state = prepared.state
    if (prepared.assembly_inputs["selected_force"] != (0., 0., 0.) or
            prepared.assembly_inputs["selected_torque"] !=
            (before["total_mass"] * 12.5, 0., 0.) or
            state.step_counter != 0xffffffff or
            state.positions != case1_prepared.state.positions or
            state.masses != case1_prepared.state.masses or
            state.ramp != terminal.ramp or state.damping != terminal.damping or
            any(any(v != 0. for v in vector) for vector in state.forces + state.velocities)):
        raise ValueError("Fresh Case-2 structural settings/state differ")
    predecessor = {"case1_checkpoint_manifest_sha256": sha(case1 / "manifest.json"),
                   "case1_report_sha256": sha(case1_report),
                   "case1_source_provenance": source1}
    provenance = {"predecessor": predecessor, "tgm_sha256": model.sha256,
                  "executable_sha256": source1["executable"],
                  "case2_test_index": 2, "case2_condition": condition,
                  "entry_policy": "fresh_structure_zero_pre_step_recomputes_source_only",
                  "settings_sha256": canonical_sha(settings),
                  "capture_script_sha256": sha(Path(__file__))}
    out.mkdir(parents=True)
    state_path = out / "state.json.gz"
    bulk_path = out / "bulk.jsonl.gz"
    control_path = out / "control.json"
    write_checkpoint(state_path, state, iteration=0,
                     source_sha256=model.sha256,
                     settings_sha256=canonical_sha(provenance),
                     observation_mode="sport_case2_source_entry")
    bulk_cells, tetra_records = write_bulk(bulk_path, state.bulk_groups)
    control = {"schema": 1, "kind": "sport_case2_source_entry_controls",
               "case1_completed_steps": steps,
               "global_scheduler_counter": history.counter,
               "adaptive_history": asdict(history),
               "carried_case1_display_counter": display,
               "observed_native_case2_entry_display_counter": None,
               "ramp": state.ramp, "damping": state.damping,
               "state_step_counter": state.step_counter,
               "node_count": len(state.positions),
               "bulk_group_cell_counts": [len(group) for group in state.bulk_groups],
               "bulk_cell_count": bulk_cells, "tetra_record_count": tetra_records,
               "selected_force_n": prepared.assembly_inputs["selected_force"],
               "selected_torque_nm": prepared.assembly_inputs["selected_torque"],
               "pressure_pa": prepared.gas.pressure_pa,
               "carcass_temperature_k": settings["carcass_temperature_k"]}
    control_path.write_text(json.dumps(control, indent=2, allow_nan=False) + "\n")
    manifest = {"schema": 1, "kind": "sport_case2_source_entry_checkpoint",
                "provenance": provenance,
                "files": {p.name: sha(p) for p in (state_path, bulk_path, control_path)}}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2,
                                                allow_nan=False) + "\n")
    restored, iteration = read_checkpoint(
        state_path, prepared.state, source_sha256=model.sha256,
        settings_sha256=canonical_sha(provenance),
        observation_mode="sport_case2_source_entry")
    if (iteration != 0 or restored != state or
            validate_bulk(bulk_path, state.bulk_groups) != (bulk_cells, tetra_records) or
            control["global_scheduler_counter"] != 68000):
        raise ValueError("Case-2 source entry checkpoint readback differs")
    report = {"schema": 1, "kind": "sport_case2_source_entry_report",
              "checkpoint_manifest_sha256": sha(out / "manifest.json"),
              "case1_terminal_error_n": metric.combined_error,
              "case1_terminal_threshold_n": metric.threshold,
              "control": control,
              "scope": "Source-only fresh Case-2 entry; native Case-2 display and entry parity unobserved"}
    (out / "report.json").write_text(json.dumps(report, indent=2,
                                             allow_nan=False) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--case1", type=Path, default=CASE1)
    args = parser.parse_args()
    result = capture(args.out, args.case1)
    print(json.dumps({"manifest_sha256": result["checkpoint_manifest_sha256"],
                      "nodes": result["control"]["node_count"],
                      "bulk_cells": result["control"]["bulk_cell_count"],
                      "scheduler": result["control"]["global_scheduler_counter"]}))


if __name__ == "__main__":
    main()
