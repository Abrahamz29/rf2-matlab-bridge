"""Replay exactly one source-only Sport225 Case-2 axisymmetric step."""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_source_sport_case2_entry import canonical_sha, sha  # noqa: E402
from predict_sport_case0_first4 import _settings  # noqa: E402
from solve_sport_case1_bounded import _source_start, COUNT, ACTIVE, SECTIONS, TGM  # noqa: E402
from tyres.reconstruction.qsa_automated import (  # noqa: E402
    AdaptiveHistory, adaptive_update, prepare_structural_test, structural_settings,
)
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step  # noqa: E402
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402
from tyres.tools.run_qsa_relaxation import read_checkpoint, write_checkpoint  # noqa: E402

ENTRY = ROOT / "tyres/output/reconstruction/sport225-case2-source-entry-20261201"


def load_entry(entry: Path):
    manifest = json.loads((entry / "manifest.json").read_text())
    control = json.loads((entry / "control.json").read_text())
    if manifest["kind"] != "sport_case2_source_entry_checkpoint":
        raise ValueError("Source Case-2 entry kind")
    for name, digest in manifest["files"].items():
        if sha(entry / name) != digest:
            raise ValueError(f"Source Case-2 entry hash {name}")
    before, _, _, _, _, _, _ = _source_start(0)
    model = load_tgm(TGM).require_valid()
    provenance = manifest["provenance"]
    if (model.sha256 != provenance["tgm_sha256"] or
            provenance["settings_sha256"] is None or
            control["global_scheduler_counter"] != 68000 or
            control["carried_case1_display_counter"] != 69):
        raise ValueError("Source Case-2 entry provenance/control")
    base = _settings(before, before["total_mass"], model.axes)
    condition = dict(gauge_pressure=model.axes["GaugePressure"][0],
                     temperature=model.axes["CarcassTemperature"][0],
                     rotation_squared=model.axes["RotationSquared"][0])
    settings, axisymmetric = structural_settings(
        base, test_index=2, total_mass=before["total_mass"], **condition)
    settings.update(ramp=control["ramp"], damping=control["damping"])
    if (not axisymmetric or canonical_sha(settings) != provenance["settings_sha256"] or
            condition != provenance["case2_condition"]):
        raise ValueError("Source Case-2 settings identity")
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    state, iteration = read_checkpoint(
        entry / "state.json.gz", prepared.state, source_sha256=model.sha256,
        settings_sha256=canonical_sha(provenance),
        observation_mode="sport_case2_source_entry")
    if iteration != 0 or state != prepared.state:
        raise ValueError("Source Case-2 entry differs from fresh TGM state")
    history = AdaptiveHistory(**control["adaptive_history"])
    return before, prepared, settings, state, history, manifest, control


def snapshot(out: Path, phase: str, state, contact, previous, history,
             metric, entry_manifest_sha: str, source_tgm_sha: str) -> dict:
    stem = f"step00001-{phase}"
    state_path = out / f"{stem}.state.json.gz"
    contact_path = out / f"{stem}.contact.f64le"
    previous_path = out / f"{stem}.active-previous-force.f64le"
    write_checkpoint(state_path, state, iteration=1 if phase != "enter" else 0,
                     source_sha256=source_tgm_sha,
                     settings_sha256=entry_manifest_sha,
                     observation_mode="sport_case2_firststep_" + phase)
    contact_path.write_bytes(struct.pack(f"<{COUNT}d", *contact))
    previous_path.write_bytes(b"".join(struct.pack("<3d", *row)
                                       for row in previous))
    return {"phase": phase, "local_completed_steps": 0 if phase == "enter" else 1,
            "state_step_counter": state.step_counter,
            "global_scheduler_counter": history.counter,
            "adaptive_history": asdict(history),
            "ramp": state.ramp, "damping": state.damping,
            "computed_convergence": None if metric is None else asdict(metric),
            "files": {p.name: sha(p) for p in (state_path, contact_path, previous_path)}}


def capture(out: Path, entry: Path = ENTRY) -> dict:
    if out.exists():
        raise ValueError("Fresh output folder required")
    before, prepared, settings, state, history, manifest, control = load_entry(entry)
    entry_manifest_sha = sha(entry / "manifest.json")
    contact = prepared.plane_magnitudes
    previous = ((0., 0., 0.),) * ACTIVE
    assembly = {**prepared.assembly_inputs,
                "bulk_topology": AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)}
    out.mkdir(parents=True)
    rows = [snapshot(out, "enter", state, contact, previous, history,
                     None, entry_manifest_sha, manifest["provenance"]["tgm_sha256"])]
    result = axisymmetric_step(
        state, assembly_inputs=assembly, gas=prepared.gas,
        step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
        previous_plane_magnitudes=contact, auto_damping=True,
        goal_load=settings["goal_load_n"], capture_stages=False, _validated=False)
    state, contact = result.state, result.assembly.plane_magnitudes
    metric = completion_metric(state.forces[:ACTIVE], total_mass=before["total_mass"],
                               full_state_count=COUNT, section_count=SECTIONS,
                               axisymmetric=True)
    rows.append(snapshot(out, "exit", state, contact, result.previous_forces,
                         history, metric, entry_manifest_sha,
                         manifest["provenance"]["tgm_sha256"]))
    update = adaptive_update(history, mean_force=metric.mean_force_norm,
                             ramp=state.ramp, user_dt_multiplier=settings["step_factor"],
                             round_to_int=round)
    history = update.history
    state = replace(state, ramp=update.ramp)
    scheduled_metric = completion_metric(
        state.forces[:ACTIVE], total_mass=before["total_mass"],
        full_state_count=COUNT, section_count=SECTIONS, axisymmetric=True)
    rows.append(snapshot(out, "scheduled", state, contact,
                         result.previous_forces, history, scheduled_metric,
                         entry_manifest_sha, manifest["provenance"]["tgm_sha256"]))
    report = {"schema": 1, "kind": "sport_case2_source_firststep",
              "source_entry_manifest_sha256": entry_manifest_sha,
              "source_entry_control_sha256": sha(entry / "control.json"),
              "source_entry_bulk_sha256": sha(entry / "bulk.jsonl.gz"),
              "source_only": True,
              "transition_model": {
                  "carried_case1_display_counter": control["carried_case1_display_counter"],
                  "native_observed_two_case1_getters_before_setup": True,
                  "native_observed_case2_first_enter_display_counter": 71,
                  "source_dynamic_recompute_before_first_step": False,
                  "source_dynamic_state_changed_by_transition": False},
              "rows": rows}
    report_path = out / "report.json"
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    (out / "manifest.json").write_text(json.dumps({
        "schema": 1, "report_sha256": sha(report_path),
        "files": {name: digest for row in rows for name, digest in row["files"].items()},
    }, indent=2) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--entry", type=Path, default=ENTRY)
    args = parser.parse_args()
    report = capture(args.out, args.entry)
    print(json.dumps({"entry_manifest_sha256": report["source_entry_manifest_sha256"],
                      "exit_error_n": report["rows"][1]["computed_convergence"]["combined_error"],
                      "scheduled_counter": report["rows"][2]["global_scheduler_counter"]}))


if __name__ == "__main__":
    main()
