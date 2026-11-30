"""Diagnose the first selected Case-0 midpoint without weakening parity gates.

This inspects a validated native counter-3 pair and a fresh TGM-built four-step
source trajectory. It does not promote a divergent capture to a passing one.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case0_midpoints import STATE_COUNT, STATE_OFFSET, validate_pair
from compare_sport_case0_firststeps import _phase
from predict_sport_case0_first4 import ACTIVE, COUNT, _settings
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update, prepare_structural_test
from tyres.reconstruction.qsa_axisymmetric import assemble_axisymmetric, axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.reconstruction.tgm_input import load_tgm


def _native_difference(old: bytes, new: bytes) -> dict:
    if len(old) != len(new) or len(new) != STATE_OFFSET + STATE_COUNT * 0xB0:
        raise ValueError("Counter-3 packet dimensions differ")
    out = {}
    for label, offset in (("forces", 0), ("velocities", 0x18),
                          ("positions", 0x30), ("masses", 0x48),
                          ("previous_forces", 0x98)):
        width = 8 if label == "masses" else 24
        exact = 0
        first = None
        for node in range(STATE_COUNT):
            a = old[STATE_OFFSET + node * 0xB0 + offset:
                    STATE_OFFSET + node * 0xB0 + offset + width]
            b = new[STATE_OFFSET + node * 0xB0 + offset:
                    STATE_OFFSET + node * 0xB0 + offset + width]
            if a == b:
                exact += 1
            elif first is None:
                first = node
        out[label] = {"exact_node_rows": exact, "total_node_rows": STATE_COUNT,
                      "first_differing_node": first}
    return out


def diagnose(folder: Path, tgm: Path, old_exit: Path | None = None,
             *, recomputes: int = 2) -> dict:
    if recomputes not in range(4):
        raise ValueError("Bounded candidate recompute count 0..3 required")
    before = json.loads((folder / "before.json").read_bytes())
    validated = validate_pair(folder, before, 3)
    model = load_tgm(tgm).require_valid()
    if model.sha256 != before["tgm_sha256"]:
        raise ValueError("Source/native TGM differs")
    settings = _settings(before, before["total_mass"], model.axes)
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    state, contact = prepared.state, prepared.plane_magnitudes
    for _ in range(recomputes):
        result = assemble_axisymmetric(
            state.positions, state.velocities, state.masses,
            bulk_groups=state.bulk_groups, plane_offset=state.plane_offset,
            patch_force=state.patch_force, width_parameter=state.width_parameter,
            inner_pressure=prepared.gas.pressure_pa, refresh_rotations=False,
            capture_stages=False, existing_forces=state.forces,
            existing_plane_magnitudes=contact, **prepared.assembly_inputs)
        state = replace(state, forces=result.forces, bulk_groups=result.bulk_groups)
        contact = result.plane_magnitudes
    assembly = prepared.assembly_inputs
    assembly["bulk_topology"] = AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)
    history = AdaptiveHistory(0, 0., 0., 0., 0)
    step = None
    for counter in range(4):
        step = axisymmetric_step(
            state, assembly_inputs=assembly, gas=prepared.gas,
            step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
            previous_plane_magnitudes=contact, auto_damping=True,
            goal_load=settings["goal_load_n"], capture_stages=False,
            _validated=counter > 0)
        state, contact = step.state, step.assembly.plane_magnitudes
        metric = completion_metric(state.forces[:ACTIVE], total_mass=before["total_mass"],
                                   full_state_count=COUNT, section_count=122,
                                   axisymmetric=True)
        if counter < 3:
            update = adaptive_update(history, mean_force=metric.mean_force_norm,
                                     ramp=state.ramp,
                                     user_dt_multiplier=settings["step_factor"],
                                     round_to_int=round)
            history = update.history
            state = replace(state, ramp=update.ramp)
    exit_raw = (folder / "counter3_exit.bin").read_bytes()
    scheduled_raw = (folder / "counter3_scheduled.bin").read_bytes()
    exit_check = _phase(exit_raw, state, history, step.previous_forces)
    update = adaptive_update(history, mean_force=metric.mean_force_norm,
                             ramp=state.ramp,
                             user_dt_multiplier=settings["step_factor"],
                             round_to_int=round)
    scheduled_state = replace(state, ramp=update.ramp)
    scheduled_check = _phase(scheduled_raw, scheduled_state,
                             update.history, step.previous_forces)
    report = {"native_pair": validated, "preintegration_recomputes_candidate": recomputes,
              "source_counter3_exit": exit_check,
              "source_counter3_scheduled": scheduled_check,
              "scope": "Validated native counter-3 pair and independent four-step source; diagnostic, not parity approval"}
    if old_exit is not None:
        report["old_native_counter3_exit_difference"] = _native_difference(
            old_exit.read_bytes(), exit_raw)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--old-exit", type=Path)
    parser.add_argument("--recomputes", type=int, default=2)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = diagnose(args.folder, args.tgm, args.old_exit,
                      recomputes=args.recomputes)
    if args.out:
        if args.out.exists():
            parser.error("Fresh output path required")
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                            encoding="utf-8")
    for phase in ("source_counter3_exit", "source_counter3_scheduled"):
        row = result[phase]
        print(phase, {key: (value["exact"], value["components"])
                      for key, value in row.items()
                      if isinstance(value, dict) and "components" in value})


if __name__ == "__main__":
    main()
