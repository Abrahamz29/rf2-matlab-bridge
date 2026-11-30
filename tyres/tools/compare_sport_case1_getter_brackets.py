"""Compare native UI-getter force brackets with two fixed-state source calls."""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_case1_first_display_getter import (  # noqa: E402
    FORCE_BRACKET_BYTES, NODES, STATE_COUNT, STATE_OFFSET, validate_capture,
)
from capture_source_sport_case1_boundary1000 import validate as validate_source  # noqa: E402
from capture_source_sport_case1_earlysteps import digest  # noqa: E402
from solve_sport_case1_bounded import _source_start, COUNT  # noqa: E402
from tyres.tools.run_qsa_relaxation import read_checkpoint  # noqa: E402
from tyres.reconstruction.qsa_axisymmetric import assemble_axisymmetric  # noqa: E402
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology  # noqa: E402

INDICES = tuple(range(4 * NODES)) + tuple(range(STATE_COUNT - 2 * NODES, STATE_COUNT))


def native_selected(raw: bytes) -> bytes:
    return b"".join(raw[STATE_OFFSET + i * 0xB0:STATE_OFFSET + i * 0xB0 + 24]
                    for i in INDICES)


def source_selected(forces) -> bytes:
    return b"".join(struct.pack("<3d", *forces[i]) for i in INDICES)


def compare(native_dir: Path, source_dir: Path) -> dict:
    before_native = json.loads((native_dir / "before.json").read_text(encoding="utf-8"))
    native = validate_capture(native_dir, before_native)
    source = validate_source(source_dir)
    before, prepared, settings, history, display_counter, provenance, _ = _source_start(0)
    original_provenance = source["source_provenance"]
    original_files = dict(original_provenance["source_files"])
    current_files = dict(provenance["source_files"])
    solver_key = "tyres/tools/solve_sport_case1_bounded.py"
    original_solver_hash = original_files.pop(solver_key)
    current_solver_hash = current_files.pop(solver_key)
    if ({**original_provenance, "source_files": original_files} !=
            {**provenance, "source_files": current_files} or
            native["case0_completed_steps"] != history.counter or
            source["display_transition"]["counter_before"] != display_counter):
        raise ValueError("Getter source/native identity")
    manifest_native = json.loads((native_dir / "manifest.json").read_text(encoding="utf-8"))
    if (manifest_native.get("source_sha256") != before_native["source_sha256"] or
            manifest_native.get("tgm_sha256") != before_native["tgm_sha256"] or
            manifest_native.get("counters") != [998, 999, 1000] or
            manifest_native.get("force_boundary_sha256") !=
            {f"force-{e['event_index']:03d}": e["packet_sha256"]
             for e in native["force_boundary_events"]}):
        raise ValueError("Getter native manifest identity")
    getter_events = [e for e in native["force_boundary_events"] if e["in_getter"]]
    if len(getter_events) != 2 or [e["getter_index"] for e in getter_events] != [42, 43]:
        raise ValueError("Expected two ordered native getter force calls")
    settings_digest = digest(json.dumps(original_provenance, sort_keys=True,
                                        separators=(",", ":"), allow_nan=False).encode())
    state, iteration = read_checkpoint(
        source_dir / "step1000-scheduled_model.state.json.gz", prepared.state,
        source_sha256=original_provenance["tgm"], settings_sha256=settings_digest,
        observation_mode="sport_case1_earlysteps_scheduled_model")
    if iteration != 1000 or state.step_counter != 999 or not prepared.gas.fixed_pressure:
        raise ValueError("Expected fixed-pressure step-1000 source state")
    contact_raw = (source_dir / "step1000-scheduled_model.contact.f64le").read_bytes()
    if len(contact_raw) != COUNT * 8:
        raise ValueError("Source contact vector length")
    contact = struct.unpack(f"<{COUNT}d", contact_raw)
    assembly_inputs = {**prepared.assembly_inputs,
                       "bulk_topology": AxisymmetricBulkTopology.prepare(state.bulk_groups, COUNT)}
    native_exit = native_selected((native_dir / "counter999_exit.bin").read_bytes())
    native_scheduled = native_selected((native_dir / "counter999_scheduled.bin").read_bytes())
    source_states = [source_selected(state.forces)]
    for _ in range(2):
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
        source_states.append(source_selected(state.forces))
    half = FORCE_BRACKET_BYTES // 2
    brackets = [(native_dir / f"force-{e['event_index']:03d}.bin").read_bytes()
                for e in getter_events]
    checks = {
        "native_exit_equals_first_getter_before": native_exit == brackets[0][:half],
        "first_getter_after_equals_second_before": brackets[0][half:] == brackets[1][:half],
        "second_getter_after_equals_native_scheduled": brackets[1][half:] == native_scheduled,
        "source_entry_equals_first_getter_before": source_states[0] == brackets[0][:half],
        "source_call1_equals_first_getter_after": source_states[1] == brackets[0][half:],
        "source_call2_equals_second_getter_after": source_states[2] == brackets[1][half:],
    }
    failed = [name for name, passed in checks.items() if not passed]
    if failed:
        raise ValueError(f"Getter force bracket mismatch: {', '.join(failed)}")
    return {"schema": 1,
            "native_manifest_sha256": digest((native_dir / "manifest.json").read_bytes()),
            "source_manifest_sha256": digest((source_dir / "manifest.json").read_bytes()),
            "source_solver_script_sha256_at_capture": original_solver_hash,
            "source_solver_script_sha256_current": current_solver_hash,
            "getter_indices": [e["getter_index"] for e in getter_events],
            "selected_force_rows": len(INDICES), "checks": checks}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_dir", type=Path)
    parser.add_argument("source_dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = compare(args.native_dir, args.source_dir)
    output = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.write_text(output, encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
