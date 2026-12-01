"""Compare a linked Sport225 native Case-1 20k run with source checkpoints.

This verifies retained packets and reports exact equality and first sampled
divergence. It performs no native or source solver work.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case1_20k import validate_capture as validate_native20
from capture_rf2_sport_case1_intermediate import validate_capture as validate_old
from compare_sport_case1_counter22_trajectory import _source
from compare_sport_case1_earlysteps import FIELDS, compare_vector

OUT = ROOT / "tyres/output/reconstruction"
NATIVE = OUT / "sport225-case1-native-20k-20261201-run1"
OLD_NATIVE = OUT / "sport225-case1-intermediate-display-20261201-run2"
LONG_SOURCE = OUT / "sport225-case1-counter22-to-success-20261201"
SOURCES = {
    2000: OUT / "sport225-case1-counter22-getter5000-source-20261201-step2000.json",
    4000: OUT / "sport225-case1-counter22-getter5000-source-20261201-step4000.json",
    10000: LONG_SOURCE / "segment-02-target-10000.json",
    18000: OUT / "sport225-case1-counter22-step18000-source-20261201.json",
    20000: LONG_SOURCE / "segment-06-target-20000.json",
}
FIELDS_AND_SIZES = (("stored_force", 0, 24), ("velocity", 0x18, 24),
                    ("position", 0x30, 24), ("mass", 0x48, 8),
                    ("plane_contact", 0x90, 8))
COUNT = 11956
STRIDE = 0xB0
STATE_OFFSET = 0x2D0


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def compare_native_rows(left: bytes, right: bytes) -> dict:
    require(len(left) == len(right) == STATE_OFFSET + COUNT * STRIDE,
            "Native packet size")
    return {name: sum(
        left[STATE_OFFSET + i * STRIDE + offset:
             STATE_OFFSET + i * STRIDE + offset + size] ==
        right[STATE_OFFSET + i * STRIDE + offset:
              STATE_OFFSET + i * STRIDE + offset + size]
        for i in range(COUNT))
        for name, offset, size in FIELDS_AND_SIZES}


def numeric_deltas(native: dict, source: dict) -> dict:
    if native.keys() != source.keys():
        raise ValueError("Scheduler field layout differs")
    return {key: native[key] - source[key] for key in native}


def compare(native_dir: Path, old_dir: Path,
            source_reports: dict[int, Path]) -> dict:
    before = read_json(native_dir / "before.json")
    old_before = read_json(old_dir / "before.json")
    native = validate_native20(native_dir, before)
    old = validate_old(old_dir, old_before)
    manifest = read_json(native_dir / "manifest.json")
    require(manifest["source_sha256"] == before["source_sha256"] ==
            old_before["source_sha256"] and
            manifest["tgm_sha256"] == before["tgm_sha256"] ==
            old_before["tgm_sha256"], "Native executable/TGM mismatch")
    require(manifest["counters"] == [p["counter"] for p in native["pairs"]],
            "Native counter plan")
    for pair in native["pairs"]:
        for phase in pair["phases"]:
            stem = f"counter{pair['counter']}_{phase['phase']}"
            require(manifest["phase_sha256"][stem] ==
                    phase["packet_sha256"] == sha(native_dir / f"{stem}.bin"),
                    f"Native packet manifest at {stem}")
    require(native["case0_success_display_counter"] ==
            old["case0_success_display_counter"] == 20 and
            native["case1_entry_display_counter"] ==
            old["case1_entry_display_counter"] == 22,
            "Case-0/Case-1 display phase")
    native_entry = read_json(native_dir / "case1-entry-ranges.json")
    old_entry = read_json(old_dir / "case1-entry-ranges.json")
    require(native_entry["display_counter"] == old_entry["display_counter"] == 22 and
            native["case1_entry"]["ramp"] == old["case1_entry"]["ramp"] and
            native["case1_entry"]["damping"] == old["case1_entry"]["damping"] and
            native["case1_entry"]["scheduler"] == old["case1_entry"]["scheduler"],
            "Case-1 entry control state differs across native runs")
    anchor_fields = compare_native_rows((native_dir / "case1-entry.bin").read_bytes(),
                                        (old_dir / "case1-entry.bin").read_bytes())
    require(all(count == COUNT for count in anchor_fields.values()),
            "Case-1 entry vectors differ across native runs")

    sources = {step: _source(source_reports[step], step) for step in source_reports}
    provenance = sources[2000][1]["provenance"]
    identity = sources[2000][0]["identity"]
    require(all(bundle[1]["provenance"] == provenance and
                bundle[0]["identity"] == identity for bundle in sources.values()),
            "Source checkpoint provenance differs")
    transition = provenance["display_transition"]
    require(identity["tgm_sha256"] == before["tgm_sha256"] and
            identity["executable_sha256"] == before["source_sha256"] and
            identity["snapshot_sha256"] == provenance["native_snapshot"] and
            transition["native_capture_manifest_sha256"] == sha(old_dir / "manifest.json") and
            transition["native_capture_observation_sha256"] == sha(old_dir / "observation.json"),
            "Source-to-old-native identity/provenance")

    rows = []
    for step in sorted(source_reports):
        pair = next((p for p in native["pairs"] if p["local_completed_steps"] == step), None)
        require(pair is not None, f"Native {step} packet missing")
        report, checkpoint_manifest, state, control = sources[step]
        exit_phase, scheduled = pair["phases"]
        require(scheduled["scheduler"]["counter"] == 20000 + step and
                scheduled["display_counter"] == control["display_counter"],
                f"Native/source step/display chronology at {step}")
        source_exit = next((x for x in control["trend"] if x["step"] == step), None)
        require(source_exit is not None, f"Source exit trend missing at {step}")
        packet = native_dir / f"counter{step - 1}_scheduled.bin"
        raw = packet.read_bytes()
        vectors = {name: compare_vector(raw, state[source_name], offset)
                   for name, (offset, source_name) in FIELDS.items()}
        if step in (2000, 4000):
            old_raw = (old_dir / f"counter{step - 1}_scheduled.bin").read_bytes()
            earlier_native_rows = compare_native_rows(raw, old_raw)
            require(all(count == COUNT for count in earlier_native_rows.values()),
                    f"Native repeat at {step} differs")
        else:
            earlier_native_rows = None
        rows.append({
            "completed_steps": step, "native_packet_sha256": sha(packet),
            "source_report_sha256": sha(source_reports[step]),
            "source_checkpoint_manifest_sha256": sha(source_reports[step].with_suffix(
                ".checkpoint") / "manifest.json"),
            "source_provenance_sha256": hashlib.sha256(json.dumps(
                checkpoint_manifest["provenance"], sort_keys=True,
                separators=(",", ":")).encode()).hexdigest(),
            "display_counter": control["display_counter"],
            "exit_error_n": {"native": exit_phase["computed_convergence"]["error_n"],
                             "source": source_exit["combined_error"],
                             "difference": exit_phase["computed_convergence"]["error_n"] -
                             source_exit["combined_error"]},
            "scheduled_error_n": {"native": scheduled["computed_convergence"]["error_n"],
                                  "source": report["latest"]["combined_error"],
                                  "difference": scheduled["computed_convergence"]["error_n"] -
                                  report["latest"]["combined_error"]},
            "ramp_difference": scheduled["ramp"] - state["ramp"],
            "damping_difference": scheduled["damping"] - state["damping"],
            "scheduler_differences": numeric_deltas(scheduled["scheduler"],
                                                     control["adaptive_history"]),
            "vectors": vectors, "earlier_native_exact_rows": earlier_native_rows,
        })
    first_force = next((r["completed_steps"] for r in rows
                        if r["vectors"]["stored_force"]["bitwise_equal_rows"] != COUNT), None)
    first_residual = next((r["completed_steps"] for r in rows
                           if r["scheduled_error_n"]["difference"] != 0), None)
    return {"schema": 1, "kind": "sport225_case1_native_20k_source_comparison",
            "native_manifest_sha256": sha(native_dir / "manifest.json"),
            "old_native_manifest_sha256": sha(old_dir / "manifest.json"),
            "source_tgm_sha256": identity["tgm_sha256"],
            "source_executable_sha256": identity["executable_sha256"],
            "entry_exact_rows": anchor_fields, "rows": rows,
            "first_sampled_force_divergence_step": first_force,
            "first_sampled_residual_divergence_step": first_residual,
            "scope": "Full 11956-row scheduled vectors at 2k/4k/10k/18k/20k; sampled divergence bounds, not exact first divergent integration"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=NATIVE)
    parser.add_argument("--old-native", type=Path, default=OLD_NATIVE)
    for step, path in SOURCES.items():
        parser.add_argument(f"--source-{step}", type=Path, default=path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = {step: getattr(args, f"source_{step}") for step in SOURCES}
    report = compare(args.native, args.old_native, source)
    if args.out.exists():
        parser.error("Fresh output path required")
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    print(json.dumps({"first_sampled_force_divergence_step":
                      report["first_sampled_force_divergence_step"],
                      "first_sampled_residual_divergence_step":
                      report["first_sampled_residual_divergence_step"],
                      "steps": [x["completed_steps"] for x in report["rows"]]}))


if __name__ == "__main__":
    main()
