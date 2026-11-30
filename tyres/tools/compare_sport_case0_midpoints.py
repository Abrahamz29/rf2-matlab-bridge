"""Compare a fresh Case-0 midpoint capture with an independent TGM replay.

The native packets are comparison targets only. The source trajectory starts
from the virgin TGM-built state and uses no native dynamic node seed.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case0_midpoints import COUNTERS, validate_capture
from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA
from compare_sport_case0_firststeps import _phase
from predict_sport_case0_first4 import COUNT, ACTIVE, _settings, prepare_case0_entry
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update, prepare_structural_test
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.tgm_input import load_tgm


def _is_exact(row: dict) -> bool:
    return (all(row[key]["exact"] == row[key]["components"] for key in
                ("positions", "velocities", "forces", "masses")) and
            all(row[key]["exact"] for key in
                ("step_counter", "ramp", "damping", "plane_offset")) and
            all(value["exact"] for value in row["scheduler"].values()) and
            row["active_previous_forces"]["exact"] ==
            row["active_previous_forces"]["components"])


def replay(before: dict, tgm: Path, packets: dict[str, bytes],
           *, counters: tuple[int, ...] = COUNTERS) -> dict:
    if not counters or tuple(sorted(set(counters))) != counters or counters[0] < 0:
        raise ValueError("Ordered unique nonnegative counters required")
    model = load_tgm(tgm).require_valid()
    if (model.sha256 != PROBE_SHA or before["tgm_sha256"] != PROBE_SHA or
            before["source_sha256"] != EXE_SHA or
            (before["nodes"], before["layers"], before["sections"]) !=
            (49, 2, 122) or before["step_counter"] != 0xffffffff or
            any(before["ui_flags"].values())):
        raise ValueError("Virgin one-point Sport225 identity required")
    scheduler = before["automatic_scheduler"]
    zero = {"previous_mean": 0., "previous_previous_mean": 0.,
            "reference_mean": 0., "counter": 0, "stagnant_samples": 0}
    if (not scheduler["adaptive_history_stable"] or
            scheduler["before"]["adaptive_history"] != zero or
            scheduler["after"]["adaptive_history"] != zero):
        raise ValueError("Virgin scheduler required")
    settings = _settings(before, before["total_mass"], model.axes)
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    state, contact = prepare_case0_entry(prepared)
    if native_total_mass(state.masses) != before["total_mass"]:
        raise ValueError("Source/native mass differs")
    history = AdaptiveHistory(0, 0., 0., 0., 0)
    assembly = prepared.assembly_inputs
    assembly["bulk_topology"] = AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)
    checks = {}
    for counter in range(counters[-1] + 1):
        step = axisymmetric_step(
            state, assembly_inputs=assembly, gas=prepared.gas,
            step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
            previous_plane_magnitudes=contact, auto_damping=True,
            goal_load=settings["goal_load_n"], capture_stages=False,
            _validated=counter > 0,
        )
        state, contact = step.state, step.assembly.plane_magnitudes
        if counter in counters:
            key = f"counter{counter}_exit"
            checks[key] = _phase(packets[key], state, history, step.previous_forces)
        metric = completion_metric(state.forces[:ACTIVE], total_mass=before["total_mass"],
                                   full_state_count=COUNT, section_count=122,
                                   axisymmetric=True)
        observation = adaptive_update(
            history, mean_force=metric.mean_force_norm, ramp=state.ramp,
            user_dt_multiplier=settings["step_factor"], round_to_int=round,
        )
        history = observation.history
        state = replace(state, ramp=observation.ramp)
        if counter in counters:
            key = f"counter{counter}_scheduled"
            checks[key] = _phase(packets[key], state, history, step.previous_forces)
    expected = tuple(f"counter{counter}_{phase}" for counter in counters
                     for phase in ("exit", "scheduled"))
    if tuple(checks) != expected:
        raise AssertionError("Case-0 midpoint chronology")
    exact = {phase: _is_exact(row) for phase, row in checks.items()}
    if not exact["counter3_exit"] or not exact["counter3_scheduled"]:
        raise ValueError("Fresh native invocation differs at known-exact counter 3")
    return {"status": "exact" if all(exact.values()) else "divergent",
            "first_divergent_phase": next((phase for phase in expected if not exact[phase]), None),
            "counters": counters, "phase_exact": exact, "checks": checks,
            "scope": "TGM-built Case-0 source replay through selected counter; no native dynamic seed"}


def compare(folder: Path, tgm: Path) -> dict:
    before_raw = (folder / "before.json").read_bytes()
    before = json.loads(before_raw)
    manifest_raw = (folder / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    observed = validate_capture(folder, before)
    saved = json.loads((folder / "observation.json").read_bytes())
    if saved != json.loads(json.dumps(observed, allow_nan=False)):
        raise ValueError("Case-0 midpoint observation changed")
    if (manifest.get("source_sha256") != EXE_SHA or
            manifest.get("tgm_sha256") != PROBE_SHA or
            hashlib.sha256(tgm.read_bytes()).hexdigest() != PROBE_SHA or
            manifest.get("counters") != list(COUNTERS) or
            manifest.get("phase_sha256") != {
                row["phase"]: row["packet_sha256"] for pair in observed["pairs"]
                for row in pair["phases"]}):
        raise ValueError("Case-0 midpoint manifest/input identity")
    packets = {phase: (folder / f"{phase}.bin").read_bytes()
               for phase in (f"counter{counter}_{suffix}" for counter in COUNTERS
                             for suffix in ("exit", "scheduled"))}
    result = replay(before, tgm, packets)
    result.update(native_manifest_sha256=hashlib.sha256(manifest_raw).hexdigest(),
                  native_before_sha256=hashlib.sha256(before_raw).hexdigest(),
                  tgm_sha256=PROBE_SHA)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = compare(args.capture, args.tgm)
    if args.out:
        if args.out.exists():
            parser.error("Fresh output path required")
        args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                            encoding="utf-8")
    print(json.dumps({"status": result["status"],
                      "first_divergent_phase": result["first_divergent_phase"]}))


if __name__ == "__main__":
    main()
