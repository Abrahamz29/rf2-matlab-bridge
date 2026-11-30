"""Replay the source axisymmetric force-only UI getter at Case-1 step 1000."""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case1_first_display import validate_capture  # noqa: E402
from capture_source_sport_case1_boundary1000 import validate as validate_source  # noqa: E402
from capture_source_sport_case1_earlysteps import digest  # noqa: E402
from compare_sport_case1_earlysteps import compare_vector  # noqa: E402
from solve_sport_case1_bounded import _source_start, COUNT, ACTIVE, SECTIONS  # noqa: E402
from tyres.tools.run_qsa_relaxation import read_checkpoint  # noqa: E402
from tyres.reconstruction.qsa_axisymmetric import assemble_axisymmetric  # noqa: E402
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology  # noqa: E402
from tyres.reconstruction.qsa_convergence import completion_metric  # noqa: E402


def replay(native_dir: Path, source_dir: Path) -> dict:
    before_native = json.loads((native_dir / "before.json").read_text(encoding="utf-8"))
    native = validate_capture(native_dir, before_native)
    source = validate_source(source_dir)
    before, prepared, settings, history, display_counter, provenance, _ = _source_start(0)
    captured_provenance = source["source_provenance"]
    fixed_fields = ("native_snapshot", "tgm", "executable", "case0_report",
                    "case0_checkpoint_manifest", "entry_recomputes",
                    "python_runtime")
    current_files = provenance["source_files"]
    captured_files = captured_provenance["source_files"]
    controller_path = "tyres/tools/solve_sport_case1_bounded.py"
    if (any(captured_provenance[key] != provenance[key] for key in fixed_fields) or
            captured_provenance["display_start"] != 19 or
            provenance["display_start"] != 22 or
            captured_files.keys() != current_files.keys() or
            any(captured_files[key] != current_files[key]
                for key in current_files if key != controller_path) or
            native["case0_completed_steps"] != history.counter or
            source["display_transition"]["counter_before"] != 19 or
            display_counter != 22):
        raise ValueError("Source/native getter replay identity")
    settings_digest = digest(json.dumps(captured_provenance, sort_keys=True,
                                        separators=(",", ":"), allow_nan=False).encode())
    path = source_dir / "step1000-scheduled_model.state.json.gz"
    state, iteration = read_checkpoint(
        path, prepared.state, source_sha256=captured_provenance["tgm"],
        settings_sha256=settings_digest,
        observation_mode="sport_case1_earlysteps_scheduled_model")
    if iteration != 1000 or state.step_counter != 999 or not prepared.gas.fixed_pressure:
        raise ValueError("Expected fixed-pressure Case-1 step-1000 checkpoint")
    contact_raw = (source_dir / "step1000-scheduled_model.contact.f64le").read_bytes()
    if len(contact_raw) != COUNT * 8:
        raise ValueError("Source contact vector length")
    contact = struct.unpack(f"<{COUNT}d", contact_raw)
    assembly_inputs = {**prepared.assembly_inputs,
                       "bulk_topology": AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)}
    native_exit = (native_dir / "counter999_exit.bin").read_bytes()
    native_scheduled = (native_dir / "counter999_scheduled.bin").read_bytes()
    results = []
    for call in (1, 2):
        assembly = assemble_axisymmetric(
            state.positions, state.velocities, state.masses,
            bulk_groups=state.bulk_groups, plane_offset=state.plane_offset,
            patch_force=state.patch_force, width_parameter=state.width_parameter,
            inner_pressure=prepared.gas.pressure_pa,
            refresh_rotations=False, capture_stages=False,
            existing_forces=state.forces,
            existing_plane_magnitudes=contact, _validated=True,
            **assembly_inputs)
        state = replace(state, forces=assembly.forces, bulk_groups=assembly.bulk_groups,
                        patch_force=assembly.feedback.patch_force,
                        width_parameter=assembly.feedback.width_parameter)
        contact = assembly.plane_magnitudes
        metric = completion_metric(state.forces[:ACTIVE],
                                   total_mass=before["total_mass"],
                                   full_state_count=COUNT, section_count=SECTIONS,
                                   axisymmetric=True)
        force_rows = [list(row) for row in state.forces]
        results.append({"call": call,
                        "vs_native_exit": compare_vector(native_exit, force_rows, 0),
                        "vs_native_scheduled": compare_vector(native_scheduled, force_rows, 0),
                        "force_error_n": metric.combined_error})
    native_error = native["pairs"][1]["phases"][1]["computed_convergence"]["error_n"]
    if (results[-1]["vs_native_scheduled"]["bitwise_equal_rows"] != COUNT or
            results[-1]["force_error_n"] != native_error):
        raise ValueError("Two getter force recomputes do not reproduce native state")
    return {"schema": 1,
            "native_manifest_sha256": digest((native_dir / "manifest.json").read_bytes()),
            "source_manifest_sha256": digest((source_dir / "manifest.json").read_bytes()),
            "method": "assemble_axisymmetric at fixed current positions/velocities, no rotation refresh or drift",
            "results": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_dir", type=Path)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = replay(args.native_dir, args.source_dir)
    output = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.write_text(output, encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
