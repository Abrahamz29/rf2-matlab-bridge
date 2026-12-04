"""Compare a source-only Sport225 Case-2 first step with the native phase packets."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case2_firststep import (  # noqa: E402
    BASE_BYTES, FULL_BYTES, validate_capture,
)
from compare_sport_case1_earlysteps import (  # noqa: E402
    FIELDS, compare_active_previous, compare_vector,
)
from compare_sport_case1_late_bracket import selected_bulk  # noqa: E402
from compare_sport_case2_entry_partial import (  # noqa: E402
    COUNT, check, scalar_rows, sha, source_bulk_subset,
)
from compare_sport_step538_bulk_history import _Stats  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402

OUT = ROOT / "tyres/output/reconstruction"
NATIVE = OUT / "sport225-case2-firststep-display69-20261201-run3"
SOURCE = OUT / "sport225-case2-source-firststep-20261201"
PHASES = (("case2_first_step_enter", "enter"),
          ("case2_first_step_exit", "exit"),
          ("case2_first_step_scheduled", "scheduled"))


def contact_rows(raw: bytes, expected: bytes) -> dict:
    check(len(expected) == COUNT * 8, "Source contact length")
    stats = _Stats()
    for i, value in enumerate(struct.unpack(f"<{COUNT}d", expected)):
        stats.add(f"node={i}",
                  struct.unpack_from("<d", raw, 0x2d0 + i * 0xb0 + 0x90)[0],
                  value)
    return stats.report()


def compare(native_dir: Path, source_dir: Path) -> dict:
    before = json.loads((native_dir / "before.json").read_text())
    native_observation = validate_capture(native_dir, before)
    check(native_observation == json.loads((native_dir / "observation.json").read_text()),
          "Native observation validation")
    native_manifest = json.loads((native_dir / "manifest.json").read_text())
    check(native_manifest["source_sha256"] == before["source_sha256"] and
          native_manifest["tgm_sha256"] == before["tgm_sha256"],
          "Native executable/TGM identity")
    source_manifest = json.loads((source_dir / "manifest.json").read_text())
    report_path = source_dir / "report.json"
    check(source_manifest["report_sha256"] == sha(report_path),
          "Source report hash")
    source = json.loads(report_path.read_text())
    entry_dir = OUT / "sport225-case2-source-entry-20261201"
    check(source["kind"] == "sport_case2_source_firststep" and
          source["source_only"] and
          source["source_entry_manifest_sha256"] == sha(entry_dir / "manifest.json") and
          source["source_entry_control_sha256"] == sha(entry_dir / "control.json") and
          source["source_entry_bulk_sha256"] == sha(entry_dir / "bulk.jsonl.gz") and
          native_manifest["tgm_sha256"] ==
          json.loads((entry_dir / "manifest.json").read_text())["provenance"]["tgm_sha256"],
          "Source identity/entry provenance")
    bulk = source_bulk_subset(entry_dir / "bulk.jsonl.gz")
    check([r["phase"] for r in source["rows"]] == [p[1] for p in PHASES],
          "Source phase order")
    rows = []
    for (native_name, phase), source_row in zip(PHASES, source["rows"]):
        meta = json.loads((native_dir / f"{native_name}.json").read_text())
        raw = (native_dir / f"{native_name}.bin").read_bytes()
        check(sha(native_dir / f"{native_name}.bin") == meta["sha256"] and
              native_manifest["case2_phase_sha256"][native_name] == meta["sha256"],
              f"Native packet hash {phase}")
        for filename, digest in source_row["files"].items():
            check(source_manifest["files"][filename] == digest and
                  sha(source_dir / filename) == digest,
                  f"Source file hash {filename}")
        stem = f"step00001-{phase}"
        with gzip.open(source_dir / f"{stem}.state.json.gz", "rt") as stream:
            state = json.load(stream)
        check(state["source_sha256"] == before["tgm_sha256"] and
              state["step_counter"] == source_row["state_step_counter"] and
              state["ramp"] == source_row["ramp"] and
              state["damping"] == source_row["damping"] and
              state["iteration"] == source_row["local_completed_steps"],
              f"Source checkpoint metadata {phase}")
        base = raw[:BASE_BYTES]
        native_forces = tuple(struct.unpack_from("<3d", base, 0x2d0 + i * 0xb0)
                              for i in range(98))
        native_metric = None if phase == "enter" else completion_metric(
            native_forces, total_mass=before["total_mass"],
            full_state_count=COUNT, section_count=122, axisymmetric=True)
        source_metric = source_row["computed_convergence"]
        history = source_row["adaptive_history"]
        scheduler = meta["scheduler"]
        packet_for_bulk = base + raw[FULL_BYTES:]
        rows.append({
            "phase": phase, "native_packet_sha256": meta["sha256"],
            "native_display_counter": meta["display_counter"],
            "native_getter_count": meta["ui_getter_count"],
            "source_local_completed_steps": source_row["local_completed_steps"],
            "step_counter_exact": meta["step"] == state["step_counter"],
            "ramp_difference": struct.unpack_from("<d", base, 0x18)[0] - state["ramp"],
            "damping_difference": struct.unpack_from("<d", base, 0x28)[0] - state["damping"],
            "scheduler_differences": {
                "counter": scheduler["counter"] - history["counter"],
                "previous_mean": scheduler["previous_mean"] - history["previous_mean"],
                "previous_previous_mean": scheduler["previous_previous_mean"] -
                    history["previous_previous_mean"],
                "reference_mean": scheduler["reference_mean"] - history["reference_mean"],
                "stagnant_samples": scheduler["stagnant"] - history["stagnant_samples"]},
            "convergence": None if native_metric is None else {
                "native_error_n": native_metric.combined_error,
                "source_error_n": source_metric["combined_error"],
                "difference_n": native_metric.combined_error - source_metric["combined_error"],
                "native_complete": native_metric.complete,
                "source_complete": source_metric["complete"]},
            "vectors": {name: compare_vector(base, state[source_name], offset)
                        for name, (offset, source_name) in FIELDS.items()},
            "mass": scalar_rows(base, 0x48, state["masses"]),
            "contact": contact_rows(base, (source_dir / f"{stem}.contact.f64le").read_bytes()),
            "active_previous_force": compare_active_previous(
                base, (source_dir / f"{stem}.active-previous-force.f64le").read_bytes()),
            "selected_bulk": selected_bulk(
                packet_for_bulk, state, bulk, int(meta["state_begin"], 16)),
        })
    return {"schema": 1, "kind": "sport225_case2_firststep_native_source_comparison",
            "native_manifest_sha256": sha(native_dir / "manifest.json"),
            "source_manifest_sha256": sha(source_dir / "manifest.json"),
            "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=NATIVE)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = compare(args.native, args.source)
    if args.out.exists():
        raise ValueError("Fresh report path required")
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"force_exact_rows": [r["vectors"]["stored_force"]["bitwise_equal_rows"]
                                          for r in report["rows"]],
                      "error_delta_n": [r["convergence"]["difference_n"]
                                        for r in report["rows"] if r["convergence"]]}))


if __name__ == "__main__":
    main()
