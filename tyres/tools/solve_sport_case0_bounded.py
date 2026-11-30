"""Bounded, resumable TGM-built Sport225 axisymmetric structural case 0.

This is an offline source trajectory. A partial run is never a lookup result.
Normal resume accepts only hash-bound, data-only checkpoints.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import io
import pickle
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from predict_sport_case0_first4 import COUNT, ACTIVE, SECTIONS, EXE_SHA, PROBE_SHA, _settings
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update, prepare_structural_test
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_display import update_axisymmetric_display
from tyres.reconstruction.tgm_input import load_tgm
from sport_case0_checkpoint import provenance, save as save_checkpoint, load as load_checkpoint

BEFORE_SHA = "63f71b2672daa309a13392ea41c9460e10a2e5d3f0f57aba2c45baad1e108259"
BEFORE = ROOT / "tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130/before.json"
TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"
LEGACY_SHA = "c73bb28ad259e07fa603feb1c8e6aabeb91bb213f581865d982bb4b06b1be49a"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def migrate_legacy(path: Path, folder: Path, template, source: dict, report: Path) -> None:
    """One-time migration of the exact locally generated legacy artifact only."""
    raw = path.read_bytes()
    if sha(raw) != LEGACY_SHA or folder.exists():
        raise ValueError("Legacy checkpoint SHA or fresh destination differs")
    allowed = {
        ("tyres.reconstruction.qsa_step", "StepState"),
        ("tyres.reconstruction.qsa_force_assembly", "PreparedBulkCell"),
        ("tyres.reconstruction.qsa_bulk", "TetraRecord"),
        ("tyres.reconstruction.qsa_automated", "AdaptiveHistory"),
    }
    class Restricted(pickle.Unpickler):
        def find_class(self, module, name):
            if (module, name) not in allowed:
                raise ValueError("Legacy pickle class not permitted")
            return super().find_class(module, name)
    data = Restricted(io.BytesIO(raw)).load()
    if data["identity"] != (BEFORE_SHA, PROBE_SHA, EXE_SHA):
        raise ValueError("Legacy input identity mismatch")
    state, contact, history, steps, display_counter, rows = (
        data[k] for k in ("state", "contact", "history", "steps", "display_counter", "rows"))
    old_report = json.loads(report.read_text(encoding="utf-8"))
    metric = completion_metric(state.forces[:ACTIVE], total_mass=native_total_mass(template.masses),
        full_state_count=COUNT, section_count=SECTIONS, axisymmetric=True)
    if (steps != old_report["steps"] or rows != old_report["trend"] or
            metric.combined_error != old_report["latest"]["combined_error"] or
            state.masses != template.masses or len(state.positions) != COUNT or
            len(state.bulk_groups) != len(template.bulk_groups)):
        raise ValueError("Legacy state/report/static-source consistency failed")
    save_checkpoint(folder, state, template, contact, history, steps, display_counter,
                    rows, source=source, count=COUNT)


def run(out: Path, *, seconds: float, max_steps: int, migrate: bool = False) -> dict:
    started = monotonic()
    before_raw, tgm_raw = BEFORE.read_bytes(), TGM.read_bytes()
    before = json.loads(before_raw)
    if (sha(before_raw) != BEFORE_SHA or sha(tgm_raw) != PROBE_SHA or
            before["source_sha256"] != EXE_SHA or before["tgm_sha256"] != PROBE_SHA or
            len(before["states"]) != COUNT or before["step_counter"] != 0xffffffff):
        raise ValueError("Sport225 source, snapshot or TGM identity changed")
    zero = {"previous_mean": 0., "previous_previous_mean": 0.,
            "reference_mean": 0., "counter": 0, "stagnant_samples": 0}
    scheduler = before["automatic_scheduler"]
    if (not scheduler["adaptive_history_stable"] or
            scheduler["before"]["adaptive_history"] != zero or
            scheduler["after"]["adaptive_history"] != zero):
        raise ValueError("Virgin zero adaptive history required")
    model = load_tgm(TGM).require_valid()
    settings = _settings(before, before["total_mass"])
    saved = out.with_suffix(".checkpoint")
    source = provenance(ROOT, BEFORE_SHA, PROBE_SHA, EXE_SHA)
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    if migrate:
        migrate_legacy(out.with_suffix(".checkpoint.pkl"), saved, prepared.state, source, out)
    if saved.exists():
        state, contact, history, steps, display_counter, rows = load_checkpoint(
            saved, prepared.state, expected_source=source, count=COUNT)
    else:
        state, contact = prepared.state, prepared.plane_magnitudes
        if native_total_mass(state.masses) != before["total_mass"]:
            raise ValueError("Source total mass differs from native")
        if any(tuple(row) != tuple(native["position"]) for row, native in
               zip(state.positions, before["states"])):
            raise ValueError("TGM-built positions differ from native start")
        history, steps, display_counter, rows = AdaptiveHistory(0, 0., 0., 0., 0), 0, 1, []
    assembly = prepared.assembly_inputs
    assembly["bulk_topology"] = AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)
    result = None
    while steps < max_steps:
        if monotonic() - started >= seconds:
            break
        result = axisymmetric_step(
            state, assembly_inputs=assembly, gas=prepared.gas,
            step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
            previous_plane_magnitudes=contact, auto_damping=True,
            goal_load=settings["goal_load_n"], capture_stages=False,
            _validated=steps > 0)
        state, contact = result.state, result.assembly.plane_magnitudes
        steps += 1
        metric = completion_metric(state.forces[:ACTIVE], total_mass=before["total_mass"],
                                   full_state_count=COUNT, section_count=SECTIONS,
                                   axisymmetric=True)
        observation = adaptive_update(history, mean_force=metric.mean_force_norm,
                                      ramp=state.ramp, user_dt_multiplier=settings["step_factor"],
                                      round_to_int=round)
        history = observation.history
        state = replace(state, ramp=observation.ramp)
        if steps % 100 == 0 or steps == 1:
            rows.append({"step": steps, "combined_error": metric.combined_error,
                         "threshold": metric.threshold, "progress_percent": metric.progress_percent,
                         "ramp": state.ramp, "damping": state.damping,
                         "mean_force_norm": metric.mean_force_norm,
                         "maximum_force_norm": metric.maximum_force_norm,
                         "adaptive_history": asdict(history)})
            target = saved.with_name(saved.name + f"-{steps:05d}")
            save_checkpoint(target, state, prepared.state, contact, history, steps,
                            display_counter, rows, source=source, count=COUNT)
            if saved.exists():
                import shutil
                shutil.rmtree(saved)
            target.rename(saved)
        if steps % 1000 == 0:
            if metric.complete:
                break
            display = update_axisymmetric_display(state, symmetric=True,
                counter=display_counter, profile_count=49, layer_count=2,
                section_count=SECTIONS)
            state, display_counter = display.state, display.counter
            target = saved.with_name(saved.name + f"-{steps:05d}-display")
            save_checkpoint(target, state, prepared.state, contact, history, steps,
                            display_counter, rows, source=source, count=COUNT)
            if saved.exists():
                import shutil
                shutil.rmtree(saved)
            target.rename(saved)
    if steps % 100:
        target = saved.with_name(saved.name + f"-{steps:05d}-final")
        save_checkpoint(target, state, prepared.state, contact, history, steps,
                        display_counter, rows, source=source, count=COUNT)
        if saved.exists():
            import shutil
            shutil.rmtree(saved)
        target.rename(saved)
    latest = completion_metric(state.forces[:ACTIVE], total_mass=before["total_mass"],
                               full_state_count=COUNT, section_count=SECTIONS, axisymmetric=True)
    completed = bool(steps % 1000 == 0 and latest.complete)
    report = {"identity": {"snapshot_sha256": BEFORE_SHA, "tgm_sha256": PROBE_SHA,
                            "executable_sha256": EXE_SHA}, "steps": steps,
              "elapsed_seconds": monotonic() - started, "complete": completed,
              "latest": asdict(latest), "trend": rows,
              "scope": "Offline source case 0; completion only at native 1000-step block boundary"}
    out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=240.)
    parser.add_argument("--max-steps", type=int, default=12000)
    parser.add_argument("--migrate-legacy", action="store_true")
    args = parser.parse_args()
    if not 1. <= args.seconds <= 300. or not 1 <= args.max_steps <= 12000:
        parser.error("Bounded seconds/max-steps required")
    result = run(args.out, seconds=args.seconds, max_steps=args.max_steps,
                 migrate=args.migrate_legacy)
    print(json.dumps({"steps": result["steps"], "complete": result["complete"],
                      "latest": result["latest"], "elapsed_seconds": result["elapsed_seconds"]}))


if __name__ == "__main__":
    main()
