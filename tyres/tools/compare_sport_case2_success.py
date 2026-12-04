"""Compare independent Case-2 success and ring-derived C with linked native packets."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import gzip
import json
import math
from pathlib import Path
import struct
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case2_success import (  # noqa: E402
    BASE_BYTES, FULL_BYTES, validate_capture as validate_success,
)
from capture_rf2_sport_case3_firststep import validate_capture as validate_linked  # noqa: E402
from compare_sport_case1_earlysteps import FIELDS, compare_vector  # noqa: E402
from compare_sport_case1_late_bracket import selected_bulk  # noqa: E402
from compare_sport_case2_entry_partial import (  # noqa: E402
    check, scalar_rows, sha, source_bulk_subset,
)
from tyres.reconstruction.qsa_native_crt_atan import load_atan_table  # noqa: E402
from tyres.reconstruction.qsa_native_crt_atan_small import atan2_observed  # noqa: E402
from tyres.reconstruction.qsa_native_crt_trig import sin_cos  # noqa: E402
from tyres.reconstruction.qsa_observers import observe_ring  # noqa: E402
from tyres.reconstruction.qsa_preparation import _field  # noqa: E402
from tyres.reconstruction.tgm_input import load_tgm  # noqa: E402

OUT = ROOT / "tyres/output/reconstruction"
NATIVE = OUT / "sport225-case2-success-20261204-run2"
LINKED = OUT / "sport225-case3-linked-firststep-20261204-run1"
SOURCE_REPORT = OUT / "sport225-case2-source-bounded-seg03-20261204.json"
CASE0 = OUT / "sport225-case0-source-current-20261130.checkpoint"
ENTRY = OUT / "sport225-case2-source-entry-20261201"
TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"
COUNT = 11956


def checkpoint(path: Path) -> tuple[dict, dict, dict]:
    manifest = json.loads((path / "manifest.json").read_text())
    check(sha(path / "state.json.gz") == manifest["state_sha256"] and
          sha(path / "control.json") == manifest["control_sha256"],
          f"Checkpoint hash {path}")
    with gzip.open(path / "state.json.gz", "rt") as stream:
        state = json.load(stream)
    control = json.loads((path / "control.json").read_text())
    return manifest, state, control


def native_state(raw: bytes) -> tuple[tuple, tuple]:
    positions = tuple(struct.unpack_from("<3d", raw, 0x2d0 + i * 0xb0 + 0x30)
                      for i in range(COUNT))
    masses = tuple(struct.unpack_from("<d", raw, 0x2d0 + i * 0xb0 + 0x48)[0]
                   for i in range(COUNT))
    return positions, masses


def matrix_rows(baseline, torque, scale: float, native: tuple) -> dict:
    source = {18: (torque.center[0] - baseline.center[0]) * scale,
              21: (torque.rotation[0] - baseline.rotation[0]) * scale}
    return {str(index): {"source": value, "native": native[index],
                         "exact": struct.pack("<d", value) ==
                                  struct.pack("<d", native[index]),
                         "difference": value - native[index]}
            for index, value in source.items()}


def compare(native_dir: Path, linked_dir: Path, source_path: Path,
            case0_dir: Path, entry_dir: Path, tgm_path: Path) -> dict:
    before = json.loads((native_dir / "before.json").read_text())
    observed = validate_success(native_dir, before)
    check(observed == json.loads((native_dir / "observation.json").read_text()),
          "Native success observation")
    native_manifest = json.loads((native_dir / "manifest.json").read_text())
    check(native_manifest["source_sha256"] == before["source_sha256"] and
          native_manifest["tgm_sha256"] == before["tgm_sha256"],
          "Native executable/TGM identity")
    report = json.loads(source_path.read_text())
    source_dir = source_path.with_suffix(".checkpoint")
    source_manifest, state, control = checkpoint(source_dir)
    baseline_manifest, baseline_state, _ = checkpoint(case0_dir)
    check(sha(source_dir / "manifest.json") == report["checkpoint_manifest_sha256"] and
          source_manifest["provenance"]["tgm"] == before["tgm_sha256"] and
          source_manifest["provenance"]["executable"] == before["source_sha256"] and
          source_manifest["provenance"]["entry_manifest_sha256"] ==
          sha(entry_dir / "manifest.json") and
          state["iteration"] == control["steps"] == report["steps"] ==
          observed["case2_completed_steps"] == 30000 and
          baseline_state["iteration"] == 20000 and
          report["complete"] and observed["computed_convergence"]["complete"],
          "Source Case-0/2 completion and provenance")
    meta = json.loads((native_dir / "case2_success.json").read_text())
    raw = (native_dir / "case2_success.bin").read_bytes()
    check(sha(native_dir / "case2_success.bin") == meta["sha256"] and
          meta["step"] == state["step_counter"] == 29999 and
          meta["scheduler"]["counter"] == control["adaptive_history"]["counter"] ==
          report["global_scheduler_counter"] == 98000 and
          meta["display_counter"] == control["display_counter"] ==
          report["display_counter"] == 100,
          "Terminal packet/control chronology")
    base = raw[:BASE_BYTES]
    vectors = {name: compare_vector(base, state[source_name], offset)
               for name, (offset, source_name) in FIELDS.items()}
    scalars = {"mass": scalar_rows(base, 0x48, state["masses"]),
               "plane_contact": scalar_rows(base, 0x90, control["contact"])}
    prepared = source_bulk_subset(entry_dir / "bulk.jsonl.gz")
    bulk = selected_bulk(base + raw[FULL_BYTES:], state, prepared,
                         int(meta["state_begin"], 16))
    history = control["adaptive_history"]
    scheduler = {key: meta["scheduler"][key] - history[key]
                 for key in ("previous_mean", "previous_previous_mean", "reference_mean")}
    scheduler["counter"] = meta["scheduler"]["counter"] - history["counter"]
    scheduler["stagnant_samples"] = (meta["scheduler"]["stagnant"] -
                                     history["stagnant_samples"])

    linked_before = json.loads((linked_dir / "before.json").read_text())
    linked_observed = validate_linked(linked_dir, linked_before)
    check(linked_observed == json.loads((linked_dir / "observation.json").read_text()) and
          linked_before["source_sha256"] == before["source_sha256"] and
          linked_before["tgm_sha256"] == before["tgm_sha256"],
          "Linked native Case-2/3 identity")
    matrix_packet = (linked_dir / "case2_matrix.bin").read_bytes()
    matrix_meta = json.loads((linked_dir / "case2_matrix.json").read_text())
    check(sha(linked_dir / "case2_matrix.bin") == matrix_meta["sha256"] and
          linked_observed["case2_matrix_sha256"] == matrix_meta["sha256"],
          "Same-callback matrix packet hash")
    native_matrix = struct.unpack_from("<36d", matrix_packet, 0x18)
    model = load_tgm(tgm_path).require_valid()
    check(model.sha256 == before["tgm_sha256"] and
          model.sha256 == linked_before["tgm_sha256"] and
          baseline_manifest["provenance"]["tgm"] == model.sha256,
          "Case-0/source/native TGM")
    factors = tuple(_field(node, "RingAndRim")[0] for node in model.nodes)
    inner = tuple(tuple(row["inner"]) for row in linked_before["profile"])
    outer = tuple(tuple(row["outer"][:2]) for row in linked_before["profile"])
    table = load_atan_table(Path(linked_before["source"]))
    observe_args = (factors, inner, outer)
    native0 = native_state((linked_dir / "case0_success.bin").read_bytes())
    native2 = native_state((linked_dir / "case2_success.bin").read_bytes())
    with ExitStack() as stack:
        stack.enter_context(patch.object(math, "atan2",
                          lambda y, x: atan2_observed(y, x, table)))
        stack.enter_context(patch.object(math, "sin", lambda a: sin_cos(a)[0]))
        stack.enter_context(patch.object(math, "cos", lambda a: sin_cos(a)[1]))
        def ring(positions, masses):
            return observe_ring(positions, masses, *observe_args,
                                section_count=122, layer_count=2)
        source0 = ring(baseline_state["positions"], baseline_state["masses"])
        source2 = ring(state["positions"], state["masses"])
        observed0 = ring(*native0)
        observed2 = ring(*native2)
    scale = 1.0 / (before["total_mass"] * 12.5)
    return {
        "schema": 1, "kind": "sport225_case2_success_native_source_comparison",
        "native_success_manifest_sha256": sha(native_dir / "manifest.json"),
        "linked_native_manifest_sha256": sha(linked_dir / "manifest.json"),
        "source_report_sha256": sha(source_path),
        "source_checkpoint_manifest_sha256": sha(source_dir / "manifest.json"),
        "source_case0_checkpoint_manifest_sha256": sha(case0_dir / "manifest.json"),
        "native_success_packet_sha256": meta["sha256"],
        "linked_matrix_packet_sha256": matrix_meta["sha256"],
        "pe_sha256": table.pe_sha256,
        "completed_steps": 30000, "display_counter": 100,
        "global_scheduler_counter": 98000,
        "residual": {"native_n": observed["computed_convergence"]["error_n"],
                     "source_n": report["latest"]["combined_error"],
                     "difference_n": observed["computed_convergence"]["error_n"] -
                                     report["latest"]["combined_error"],
                     "threshold_n": observed["computed_convergence"]["threshold_n"]},
        "ramp_difference": struct.unpack_from("<d", base, 0x18)[0] - state["ramp"],
        "damping_difference": struct.unpack_from("<d", base, 0x28)[0] - state["damping"],
        "scheduler_differences": scheduler,
        "vectors": vectors, "scalars": scalars, "selected_bulk": bulk,
        "matrix": {
            "native_c18": native_matrix[18], "native_c21": native_matrix[21],
            "source_checkpoint_nodes": matrix_rows(source0, source2, scale, native_matrix),
            "native_linked_nodes": matrix_rows(observed0, observed2, scale, native_matrix),
            "source_baseline_ring": {"center": source0.center,
                                     "rotation": source0.rotation},
            "source_case2_ring": {"center": source2.center,
                                  "rotation": source2.rotation},
            "native_baseline_ring": {"center": observed0.center,
                                     "rotation": observed0.rotation},
            "native_case2_ring": {"center": observed2.center,
                                  "rotation": observed2.rotation}},
        "limits": ["Success packet excludes live QSA+0x2b8 matrix; linked native packet supplies it in the same Case-2 callback.",
                   "144 of 5856 bulk cells sampled.",
                   "Intermediate source Case-2 displays use a Case-1 policy carried as a hypothesis; first native display and terminal control were observed."]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native", type=Path, default=NATIVE)
    parser.add_argument("--linked", type=Path, default=LINKED)
    parser.add_argument("--source", type=Path, default=SOURCE_REPORT)
    parser.add_argument("--case0", type=Path, default=CASE0)
    parser.add_argument("--entry", type=Path, default=ENTRY)
    parser.add_argument("--tgm", type=Path, default=TGM)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    report = compare(args.native, args.linked, args.source,
                     args.case0, args.entry, args.tgm)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({
        "force_exact_rows": report["vectors"]["stored_force"]["bitwise_equal_rows"],
        "residual_difference_n": report["residual"]["difference_n"],
        "source_matrix_exact": sum(r["exact"] for r in
                                   report["matrix"]["source_checkpoint_nodes"].values()),
        "native_node_matrix_exact": sum(r["exact"] for r in
                                        report["matrix"]["native_linked_nodes"].values())}))


if __name__ == "__main__":
    main()
