"""Replay the two observed Case-0 UI force refreshes from the pinned TGM."""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_qsa_matrix import digest
from capture_rf2_sport_case0_initial_getters import (PACKET_BYTES, STATE_BYTES,
                                                      STATE_OFFSET, validate_capture)
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA
from predict_sport_case0_first4 import _settings
from tyres.reconstruction.qsa_automated import prepare_structural_test
from tyres.reconstruction.qsa_axisymmetric import assemble_axisymmetric, axisymmetric_step
from tyres.reconstruction.tgm_input import load_tgm

COUNT = 11956
STRIDE = 0xB0


def compare_vectors(source, native: bytes, offset: int) -> dict:
    exact = 0
    first = None
    for row in range(COUNT):
        for axis, value in enumerate(source[row]):
            at = STATE_OFFSET + row * STRIDE + offset + axis * 8
            measured = struct.unpack_from("<d", native, at)[0]
            if struct.pack("<d", value) == native[at:at + 8]:
                exact += 1
            elif first is None:
                first = {"row": row, "axis": axis, "source": value, "native": measured}
    return {"exact": exact, "total": COUNT * 3, "first_mismatch": first}


def compare_scalars(source, native: bytes, offset: int) -> dict:
    exact = 0
    first = None
    for row, value in enumerate(source):
        at = STATE_OFFSET + row * STRIDE + offset
        measured = struct.unpack_from("<d", native, at)[0]
        if struct.pack("<d", value) == native[at:at + 8]:
            exact += 1
        elif first is None:
            first = {"row": row, "source": value, "native": measured}
    return {"exact": exact, "total": COUNT, "first_mismatch": first}


def fields(state, magnitudes, raw: bytes) -> dict:
    return {"forces": compare_vectors(state.forces, raw, 0),
            "velocities": compare_vectors(state.velocities, raw, 0x18),
            "positions": compare_vectors(state.positions, raw, 0x30),
            "masses": compare_scalars(state.masses, raw, 0x48),
            "plane_contact": compare_scalars(magnitudes, raw, 0x90)}


def compare(folder: Path, tgm: Path, previous: Path | None = None) -> dict:
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    if digest(tgm.read_bytes()) != PROBE_SHA or before["tgm_sha256"] != PROBE_SHA:
        raise ValueError("Pinned Sport225 TGM required")
    observed = validate_capture(folder, before)
    if observed["case0_initial_getters"] != 2 or observed["setup_after_getters"] != 0:
        raise ValueError("This replay requires setup then two initial getters")
    saved = json.loads((folder / "observation.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if observed != saved or any(manifest["phase_sha256"][f"event-{i:03d}"] !=
                                observed["phases"][i]["packet_sha256"]
                                for i in range(11)):
        raise ValueError("Capture observation or manifest changed")
    packets = [(folder / f"event-{i:03d}.bin").read_bytes() for i in range(11)]
    if any(len(packet) != PACKET_BYTES for packet in packets):
        raise ValueError("Packet length")
    model = load_tgm(tgm).require_valid()
    settings = _settings(before, before["total_mass"], model.axes)
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    state, magnitudes = prepared.state, prepared.plane_magnitudes
    stages = {"setup_exit": fields(state, magnitudes, packets[0])}
    for getter, before_index, after_index in ((0, 2, 3), (1, 6, 7)):
        stages[f"getter{getter}_before_force"] = fields(state, magnitudes,
                                                          packets[before_index])
        assembly = assemble_axisymmetric(
            state.positions, state.velocities, state.masses,
            bulk_groups=state.bulk_groups, plane_offset=state.plane_offset,
            patch_force=state.patch_force, width_parameter=state.width_parameter,
            inner_pressure=prepared.gas.pressure_pa, refresh_rotations=False,
            capture_stages=False, existing_forces=state.forces,
            existing_plane_magnitudes=magnitudes, **prepared.assembly_inputs)
        state = replace(state, forces=assembly.forces, bulk_groups=assembly.bulk_groups)
        magnitudes = assembly.plane_magnitudes
        stages[f"getter{getter}_after_force"] = fields(state, magnitudes,
                                                         packets[after_index])
    stages["first_step_before"] = fields(state, magnitudes, packets[9])
    step = axisymmetric_step(
        state, assembly_inputs=prepared.assembly_inputs, gas=prepared.gas,
        step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
        previous_plane_magnitudes=magnitudes, auto_damping=True,
        goal_load=settings["goal_load_n"], capture_stages=False)
    stages["first_step_after"] = fields(step.state, step.assembly.plane_magnitudes,
                                          packets[10])
    previous_stages = {}
    if previous is not None:
        older_before = json.loads((previous / "before.json").read_text(encoding="utf-8"))
        if (older_before["source_sha256"] != before["source_sha256"] or
                older_before["tgm_sha256"] != before["tgm_sha256"]):
            raise ValueError("Previous native executable/TGM identity")
        for label, current, old_name in (("first_step_before", 9, "case0_start.bin"),
                                         ("first_step_after", 10, "case0_counter0_exit.bin")):
            old = (previous / old_name).read_bytes()
            old_meta = json.loads((previous / old_name.replace(".bin", "-ranges.json"))
                                  .read_text(encoding="utf-8"))
            if len(old) != STATE_OFFSET + STATE_BYTES:
                raise ValueError("Previous native Case-0 packet length")
            if old_meta["sha256"] != digest(old):
                raise ValueError("Previous native packet hash")
            previous_stages[label] = {
                "fields": {name: {"exact_bytes": sum(
                    packets[current][STATE_OFFSET + row * STRIDE + offset:
                                     STATE_OFFSET + row * STRIDE + offset + size] ==
                    old[STATE_OFFSET + row * STRIDE + offset:
                        STATE_OFFSET + row * STRIDE + offset + size]
                    for row in range(COUNT)), "total_rows": COUNT}
                    for name, offset, size in (("forces", 0, 24), ("velocities", 0x18, 24),
                                               ("positions", 0x30, 24), ("masses", 0x48, 8),
                                               ("plane_contact", 0x90, 8))},
                "full_state_sha256_equal": digest(packets[current][STATE_OFFSET:STATE_OFFSET + STATE_BYTES]) ==
                digest(old[STATE_OFFSET:])}
    exact = all(check["exact"] == check["total"]
                for stage in stages.values() for check in stage.values())
    return {"status": "exact" if exact else "divergent", "stages": stages,
            "previous_native": previous_stages,
            "scope": "Two initial UI force calls and first integration from TGM-built state; does not establish cause of 18k/20k completion split"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--previous-native", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.capture, args.tgm, args.previous_native)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    print(json.dumps({"status": result["status"], "stages": list(result["stages"])},
                     indent=2))


if __name__ == "__main__":
    main()
