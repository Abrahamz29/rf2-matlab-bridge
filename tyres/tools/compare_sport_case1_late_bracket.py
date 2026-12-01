"""Compare all captured late Case-1 phases with checkpointed source replay."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case1_late_bracket import (  # noqa: E402
    BASE_BYTES, BULK_SECTIONS, CELL_SIZE, validate_capture,
)
from compare_sport_case1_earlysteps import (  # noqa: E402
    FIELDS, compare_active_previous, compare_vector,
)
from compare_sport_step538_bulk_history import _cell, _Stats  # noqa: E402
from solve_sport_case1_bounded import _source_start, COUNT, ACTIVE  # noqa: E402

OUT = ROOT / "tyres/output/reconstruction"
NATIVE = OUT / "sport225-case1-late-bracket-native-20261201-run1"
SOURCE = OUT / "sport225-case1-late-bracket-source-20261201"
SOURCE_10K = OUT / "sport225-case1-counter22-to-success-20261201/segment-02-target-10000.checkpoint"
SOURCE_18K = OUT / "sport225-case1-counter22-step18000-source-20261201.checkpoint"
STATE_OFFSET = 0x2d0
STRIDE = 0xb0


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def scalar_rows(raw: bytes, source: bytes, offset: int) -> dict:
    values = struct.unpack(f"<{COUNT}d", source)
    stats = _Stats()
    for i, value in enumerate(values):
        actual = struct.unpack_from("<d", raw, STATE_OFFSET + i * STRIDE + offset)[0]
        stats.add(f"node={i}", actual, value)
    return stats.report()


def mass_rows(raw: bytes, masses: list) -> dict:
    stats = _Stats()
    for i, value in enumerate(masses):
        actual = struct.unpack_from("<d", raw, STATE_OFFSET + i * STRIDE + 0x48)[0]
        stats.add(f"node={i}", actual, value)
    return stats.report()


def selected_bulk(raw: bytes, state: dict, prepared, state_base: int) -> dict:
    source_cells = {}
    for group_index, group in enumerate(prepared.state.bulk_groups):
        # group_bulk_cells preserves native section/profile insertion order.
        sections = [s for s in range(122) if (s & 1) == (group_index >> 2)]
        profiles = [p for p in range(48) if (p & 1) == (group_index & 1)]
        for n, cell in enumerate(group):
            section, profile = sections[n // len(profiles)], profiles[n % len(profiles)]
            source_cells[section * 48 + profile] = (group_index, n, cell)
    check(len(source_cells) == 122 * 48, "Source bulk topology dimensions")
    fields = {name: _Stats() for name in (
        "reference_position", "thermal_scale", "rotation", "gradients",
        "lambda_scaled", "mu_scaled", "geometry_map")}
    for section_order, section in enumerate(BULK_SECTIONS):
        for profile in range(48):
            spatial = section * 48 + profile
            group_index, group_pos, source_cell = source_cells[spatial]
            start = BASE_BYTES + (section_order * 48 + profile) * CELL_SIZE
            block = raw[start:start + CELL_SIZE]
            _, reference, thermal, records = _cell(
                block, state_base, tuple(source_cell.nodes))
            rotations = state["bulk_rotations"][group_index][group_pos]
            for name, actual, expected in (
                ("reference_position", [x for row in reference for x in row],
                 [x for row in source_cell.reference_positions for x in row]),
                ("thermal_scale", (thermal,), (source_cell.thermal_scale,)),
            ):
                for component, (a, b) in enumerate(zip(actual, expected)):
                    fields[name].add(f"cell={spatial},component={component}", a, b)
            for t, (native_record, source_record, rotation) in enumerate(
                    zip(records, source_cell.tetra_records, rotations)):
                variants = (
                    ("rotation", native_record.rotation, rotation),
                    ("gradients", [x for row in native_record.gradients for x in row],
                     [x for row in source_record.gradients for x in row]),
                    ("lambda_scaled", (native_record.lambda_scaled,),
                     (source_record.lambda_scaled,)),
                    ("mu_scaled", (native_record.mu_scaled,), (source_record.mu_scaled,)),
                    ("geometry_map", [x for row in native_record.geometry_map for x in row],
                     [x for row in source_record.geometry_map for x in row]),
                )
                for name, actual, expected in variants:
                    for component, (a, b) in enumerate(zip(actual, expected)):
                        fields[name].add(f"cell={spatial},tetra={t},component={component}", a, b)
    return {name: stats.report() for name, stats in fields.items()}


def compare(native_dir: Path, source_dir: Path) -> dict:
    before = json.loads((native_dir / "before.json").read_text())
    native = validate_capture(native_dir, before)
    observed = json.loads((native_dir / "observation.json").read_text())
    check(json.loads(json.dumps(native)) == observed,
          "Native recorded observation validation")
    native_manifest = json.loads((native_dir / "manifest.json").read_text())
    check(native_manifest["source_sha256"] == before["source_sha256"] and
          native_manifest["tgm_sha256"] == before["tgm_sha256"],
          "Native executable/TGM identity")
    source_manifest = json.loads((source_dir / "manifest.json").read_text())
    source_raw = (source_dir / "report.json").read_bytes()
    check(source_manifest["report_sha256"] == hashlib.sha256(source_raw).hexdigest(),
          "Source report hash")
    source = json.loads(source_raw)
    check(source["kind"] == "source_sport_case1_late_bracket" and
          source["start_checkpoint_manifest_sha256"] == sha(
              OUT / "sport225-case1-counter22-to-success-20261201/segment-01-target-10000.checkpoint/manifest.json") and
          list(source["points"]) == [p["local_completed_steps"] for p in native["pairs"]],
          "Source checkpoint plan/start")
    before_source, prepared, _, _, _, provenance, _ = _source_start(0)
    check(source["source_provenance"] == provenance and
          provenance["tgm"] == before["tgm_sha256"] and
          provenance["executable"] == before["source_sha256"] and
          before_source["total_mass"] == before["total_mass"],
          "Native/source provenance")
    rows_by_phase = {(r["step"], r["phase"]): r for r in source["rows"]}
    for step, validated in ((10000, SOURCE_10K), (18000, SOURCE_18K)):
        with gzip.open(source_dir / f"step{step:05d}-scheduled.state.json.gz", "rt") as stream:
            replayed = json.load(stream)
        with gzip.open(validated / "state.json.gz", "rt") as stream:
            reference = json.load(stream)
        dynamic = ("forces", "velocities", "positions", "masses", "ramp",
                   "damping", "step_counter", "plane_offset", "patch_force",
                   "width_parameter", "bulk_rotations")
        check(all(replayed[key] == reference[key] for key in dynamic),
              f"Replay differs from independently validated step {step}")
    rows = []
    for pair in native["pairs"]:
        step = pair["local_completed_steps"]
        for native_phase in pair["phases"]:
            phase = native_phase["phase"]
            row = rows_by_phase[step, phase]
            stem = f"step{step:05d}-{phase}"
            for name, digest in row["files"].items():
                check(source_manifest["files"][name] == digest and
                      sha(source_dir / name) == digest, f"Source snapshot hash {name}")
            with gzip.open(source_dir / f"{stem}.state.json.gz", "rt") as stream:
                state = json.load(stream)
            check(state["iteration"] == step and state["source_sha256"] == provenance["tgm"] and
                  state["ramp"] == row["ramp"] and state["damping"] == row["damping"],
                  f"Source phase metadata {stem}")
            raw = (native_dir / f"counter{step - 1}_{phase}.bin").read_bytes()
            check(native_phase["packet_sha256"] == hashlib.sha256(raw).hexdigest(),
                  f"Native packet hash {stem}")
            check(native_manifest["phase_sha256"][f"counter{step - 1}_{phase}"] ==
                  native_phase["packet_sha256"], f"Native manifest hash {stem}")
            base = raw[:BASE_BYTES]
            vectors = {name: compare_vector(base, state[source_name], offset)
                       for name, (offset, source_name) in FIELDS.items()}
            previous = (source_dir / f"{stem}.active-previous-force.f64le").read_bytes()
            contact = (source_dir / f"{stem}.contact.f64le").read_bytes()
            row_report = {
                "step": step, "phase": phase,
                "native_packet_sha256": native_phase["packet_sha256"],
                "source_state_sha256": row["files"][f"{stem}.state.json.gz"],
                "error_n_difference": native_phase["computed_convergence"]["error_n"] - row["combined_error_n"],
                "ramp_difference": native_phase["ramp"] - row["ramp"],
                "damping_difference": native_phase["damping"] - row["damping"],
                "display_counter_difference": native_phase["display_counter"] - row["display_counter"],
                "scheduler": {key: native_phase["scheduler"][key] - value
                              for key, value in row["adaptive_history"].items()},
                "vectors": vectors,
                "mass": mass_rows(base, state["masses"]),
                "contact": scalar_rows(base, contact, 0x90),
                "active_previous_force": compare_active_previous(base, previous),
                "selected_bulk": selected_bulk(
                    raw, state, prepared, int(native_phase["state_begin"], 16)),
            }
            rows.append(row_report)
    first_force = next((r for r in rows if r["vectors"]["stored_force"]["bitwise_equal_rows"] != COUNT), None)
    first_residual = next((r for r in rows if r["error_n_difference"] != 0), None)
    return {"schema": 1, "kind": "sport225_case1_late_bracket_comparison",
            "native_manifest_sha256": sha(native_dir / "manifest.json"),
            "source_manifest_sha256": sha(source_dir / "manifest.json"),
            "validated_source_10k_manifest_sha256": sha(SOURCE_10K / "manifest.json"),
            "validated_source_18k_manifest_sha256": sha(SOURCE_18K / "manifest.json"),
            "first_sampled_force_divergence": None if first_force is None else
            {"step": first_force["step"], "phase": first_force["phase"]},
            "first_sampled_residual_divergence": None if first_residual is None else
            {"step": first_residual["step"], "phase": first_residual["phase"]},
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
    print(json.dumps({"first_force": report["first_sampled_force_divergence"],
                      "first_residual": report["first_sampled_residual_divergence"]}))


if __name__ == "__main__":
    main()
