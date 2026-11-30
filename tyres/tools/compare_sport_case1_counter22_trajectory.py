"""Verify retained Sport225 Case-1 source checkpoints against native phases.

This compares the matched 20,000-step Case-0 / Case-1-display-counter-22
branch. It performs no solver or native process work.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case1_intermediate import validate_capture as validate_intermediate  # noqa: E402
from capture_rf2_sport_case1_midpoints import validate_capture as validate_midpoint  # noqa: E402
from compare_sport_case1_earlysteps import FIELDS, compare_vector  # noqa: E402

OUT_ROOT = ROOT / "tyres/output/reconstruction"
DEFAULT_SOURCE = {
    step: OUT_ROOT / f"sport225-case1-counter22-getter5000-source-20261201-step{step}.json"
    for step in (2000, 4000, 5000)
}
DEFAULT_INTERMEDIATE = OUT_ROOT / "sport225-case1-intermediate-display-20261201-run2"
DEFAULT_MIDPOINT = OUT_ROOT / "sport225-case1-midpoints-20261130-2243"


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _source(report_path: Path, step: int) -> tuple[dict, dict, dict, dict]:
    folder = report_path.with_suffix(".checkpoint")
    report, manifest = _read_json(report_path), _read_json(folder / "manifest.json")
    state_path, control_path = folder / "state.json.gz", folder / "control.json"
    _require(_sha(folder / "manifest.json") == report["checkpoint_manifest_sha256"],
             f"Source checkpoint manifest hash at step {step}")
    _require(_sha(state_path) == manifest["state_sha256"] and
             _sha(control_path) == manifest["control_sha256"],
             f"Source checkpoint payload hash at step {step}")
    with gzip.open(state_path, "rt", encoding="utf-8") as handle:
        state = json.load(handle)
    control = _read_json(control_path)
    _require(report["steps"] == control["steps"] == state["iteration"] == step and
             state["step_counter"] == step - 1,
             f"Source step or solver counter at {step}")
    _require(report["display_start"] == manifest["provenance"]["display_start"] == 22 and
             report["entry_recomputes"] == manifest["provenance"]["entry_recomputes"] == 0 and
             control["display_counter"] == 22 + step // 1000,
             f"Source Case-1 display identity at {step}")
    _require(report["global_scheduler_counter"] == 20000 + step,
             f"Source global scheduler counter at {step}")
    return report, manifest, state, control


def compare(source_reports: dict[int, Path], native_intermediate: Path,
            native_midpoint: Path) -> dict:
    native_dirs = (native_intermediate, native_midpoint)
    native_before = [_read_json(p / "before.json") for p in native_dirs]
    native = [validate_intermediate(native_dirs[0], native_before[0]),
              validate_midpoint(native_dirs[1], native_before[1])]
    _require(all(x["case0_completed_steps"] == 20000 for x in native),
             "Native Case-0 terminal duration")
    _require(native[0]["case0_success_display_counter"] == 20 and
             native[0]["case1_entry_display_counter"] == 22,
             "Native Case-1 display transition")
    _require(all(x["case1_entry"]["scheduler"]["counter"] == 20000 for x in native),
             "Native Case-1 entry scheduler")
    _require(native_before[0]["tgm_sha256"] == native_before[1]["tgm_sha256"] and
             native_before[0]["source_sha256"] == native_before[1]["source_sha256"],
             "Native executable/TGM identity differs between captures")
    sources = {step: _source(source_reports[step], step) for step in (2000, 4000, 5000)}
    provenance = sources[2000][1]["provenance"]
    _require(all(bundle[1]["provenance"] == provenance for bundle in sources.values()),
             "Source checkpoint provenance differs between segments")
    identity = sources[2000][0]["identity"]
    _require(all(bundle[0]["identity"] == identity for bundle in sources.values()),
             "Source report identity differs between segments")
    _require(identity["tgm_sha256"] == provenance["tgm"] == native_before[0]["tgm_sha256"] and
             identity["executable_sha256"] == provenance["executable"] == native_before[0]["source_sha256"] and
             identity["snapshot_sha256"] == provenance["native_snapshot"],
             "Source/native executable, TGM or entry snapshot identity")
    transition = provenance["display_transition"]
    _require(transition["source_case0_checkpoint"] == 19 and
             transition["native_case0_success"] == 20 and
             transition["native_case1_entry"] == 22 and
             transition["native_capture_manifest_sha256"] == _sha(native_intermediate / "manifest.json") and
             transition["native_capture_observation_sha256"] == _sha(native_intermediate / "observation.json"),
             "Source display transition is not bound to native intermediate capture")

    rows = []
    for step, native_dir, capture in ((2000, native_intermediate, native[0]),
                                      (4000, native_intermediate, native[0]),
                                      (5000, native_midpoint, native[1])):
        report, manifest, state, control = sources[step]
        pair = next((p for p in capture["pairs"] if p["local_completed_steps"] == step), None)
        _require(pair is not None and pair["counter"] == step - 1 and
                 [p["phase"] for p in pair["phases"]] == ["exit", "scheduled"],
                 f"Native step {step} exit/scheduled phase alignment")
        exit_phase, scheduled = pair["phases"]
        _require(scheduled["scheduler"]["counter"] == 20000 + step and
                 control["adaptive_history"] == scheduled["scheduler"],
                 f"Adaptive scheduler history at step {step}")
        if "display_counter" in scheduled:
            _require(scheduled["display_counter"] == control["display_counter"],
                     f"Native/source display counter at step {step}")
        _require(control["trend"][-1]["step"] == step and
                 control["trend"][-1]["combined_error"] == exit_phase["computed_convergence"]["error_n"] and
                 report["latest"]["combined_error"] == scheduled["computed_convergence"]["error_n"],
                 f"Exit or scheduled force-error scalar at step {step}")
        _require(state["ramp"] == scheduled["ramp"] and
                 state["damping"] == scheduled["damping"],
                 f"Ramp/damping at step {step}")
        packet = native_dir / f"counter{step - 1}_scheduled.bin"
        raw = packet.read_bytes()
        vectors = {name: compare_vector(raw, state[source_name], offset)
                   for name, (offset, source_name) in FIELDS.items()}
        force = vectors["stored_force"]
        _require(force["changed_active_rows"] == force["changed_inactive_rows"] == 0,
                 f"Stored-force bit parity at step {step}")
        position, velocity = vectors["position"], vectors["velocity"]
        _require(position["changed_active_rows"] == 0 and
                 position["max_abs_inactive_component"] <= 6e-17 and
                 velocity["max_abs_active_component"] <= 2e-17 and
                 velocity["max_abs_inactive_component"] <= 1.2e-16,
                 f"Position/velocity display-rounding bound at step {step}")
        rows.append({"completed_steps": step, "native_capture": str(native_dir),
                     "native_phase": "scheduled", "native_packet_sha256": _sha(packet),
                     "source_report_sha256": _sha(source_reports[step]),
                     "source_checkpoint_manifest_sha256": _sha(source_reports[step].with_suffix(".checkpoint") / "manifest.json"),
                     "display_counter": control["display_counter"],
                     "exit_error_n": exit_phase["computed_convergence"]["error_n"],
                     "scheduled_error_n": scheduled["computed_convergence"]["error_n"],
                     "ramp": state["ramp"], "damping": state["damping"],
                     "adaptive_history": control["adaptive_history"], "vectors": vectors,
                     "source_provenance_sha256": hashlib.sha256(
                         json.dumps(manifest["provenance"], sort_keys=True,
                                    separators=(",", ":")).encode()).hexdigest()})
    return {"schema": 1, "kind": "sport225_case1_counter22_trajectory_parity",
            "native_intermediate_manifest_sha256": _sha(native_intermediate / "manifest.json"),
            "native_midpoint_manifest_sha256": _sha(native_midpoint / "manifest.json"),
            "source_tgm_sha256": identity["tgm_sha256"],
            "source_executable_sha256": identity["executable_sha256"],
            "rows": rows, "status": "exact_forces_residual_scheduler_and_bounded_display_rounding"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for step in (2000, 4000, 5000):
        parser.add_argument(f"--source-{step}", type=Path, default=DEFAULT_SOURCE[step])
    parser.add_argument("--native-intermediate", type=Path, default=DEFAULT_INTERMEDIATE)
    parser.add_argument("--native-midpoint", type=Path, default=DEFAULT_MIDPOINT)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = {step: getattr(args, f"source_{step}") for step in (2000, 4000, 5000)}
    report = compare(source, args.native_intermediate, args.native_midpoint)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "steps": [r["completed_steps"] for r in report["rows"]],
                      "out": str(args.out)}))


if __name__ == "__main__":
    main()
