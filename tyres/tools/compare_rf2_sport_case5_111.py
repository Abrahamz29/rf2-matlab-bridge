"""Compare step-99..107 bracketed Sport225 case-5 nodes and rotations with source.

The source begins at a *current-format*, hash-bound counter-32 checkpoint.
Native counter 97 must match before interpreting later selected differences.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
import math
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA, digest
from capture_rf2_sport_case5_111 import (
    COUNTERS, PHASES, STATE_COUNT, STATE_OFFSET, VECTOR_FIELDS,
    CHUNKS, CHUNK_CELLS, CELL_COUNT, CELL_PACKET_BYTES,
    validate_capture,
)
from capture_rf2_sport_patch_rotation_refresh import validate_bulk_idle
from capture_rf2_sport_qsa_matrix_probe import AXES, NODES, PROBE_SHA, probe_record
from compare_sport_case5_start_to512 import _start, _target
from compare_sport_step512_to538 import _controls
from qsa_replay_checkpoint import load as load_checkpoint, source_digest
from tyres.reconstruction.native_bulk import NativeHexForce
from tyres.reconstruction.qsa_initialization import bulk_cells
from tyres.reconstruction.qsa_automated import adaptive_update
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.qsa_relaxation_driver import refresh_observation
from tyres.reconstruction.qsa_step import nonaxisymmetric_step
from tyres.reconstruction.tgm_input import load_tgm


def _same_binary64(a: float, b: float) -> bool:
    return struct.pack("<d", a) == struct.pack("<d", b)


def _vector_comparison(source, raw: bytes, field: int) -> dict:
    if len(source) != STATE_COUNT:
        raise ValueError("Source node count differs")
    count, largest, first = 0, 0.0, None
    for i, row in enumerate(source):
        if len(row) != 3:
            raise ValueError("Source vector width differs")
        native = struct.unpack_from("<3d", raw, STATE_OFFSET + i * 0xb0 + field)
        for axis, (x, y) in enumerate(zip(row, native)):
            if not math.isfinite(x) or not math.isfinite(y):
                raise ValueError("Nonfinite vector in comparison")
            if _same_binary64(x, y):
                count += 1
            elif first is None:
                first = {"node": i, "axis": axis, "source": x, "native": y}
            largest = max(largest, abs(x-y))
    return {"exact": count, "components": STATE_COUNT * 3,
            "max_abs": largest, "first_mismatch": first}


def _scalar(source: float | int, native: float | int) -> dict:
    exact = (_same_binary64(float(source), float(native)) if
             isinstance(source, float) and isinstance(native, float) else source == native)
    return {"source": source, "native": native, "exact": exact}


def _phase(folder: Path, counter: int, phase: str, state, history,
           *, previous_forces=None, global_counter_delta: int = 0) -> dict:
    name = f"counter{counter}_{phase}"
    raw = (folder / f"{name}.bin").read_bytes()
    header = raw[:0x2a0]
    globals_ = raw[0x2a0:STATE_OFFSET]
    vectors = {
        "position": _vector_comparison(state.positions, raw, VECTOR_FIELDS["position"]),
        "velocity": _vector_comparison(state.velocities, raw, VECTOR_FIELDS["velocity"]),
        "current_force": _vector_comparison(state.forces, raw, VECTOR_FIELDS["current_force"]),
    }
    # The checkpoint stores the current force after counter 32. It cannot
    # reconstruct the *previous* force for that same counter without state 31.
    if previous_forces is not None:
        vectors["previous_force"] = _vector_comparison(
            previous_forces, raw, VECTOR_FIELDS["previous_force"])
    scalars = {
        "step_counter": _scalar(state.step_counter, struct.unpack_from("<I", header, 4)[0]),
        "ramp": _scalar(state.ramp, struct.unpack_from("<d", header, 0x18)[0]),
        "damping": _scalar(state.damping, struct.unpack_from("<d", header, 0x28)[0]),
        "plane_offset": _scalar(state.plane_offset, struct.unpack_from("<d", header, 0x88)[0]),
        "global_counter": _scalar(history.counter, struct.unpack_from("<I", globals_, 0x18)[0]),
        "previous_mean": _scalar(history.previous_mean, struct.unpack_from("<d", globals_, 0)[0]),
        "previous_previous_mean": _scalar(history.previous_previous_mean,
                                          struct.unpack_from("<d", globals_, 8)[0]),
        "reference_mean": _scalar(history.reference_mean,
                                  struct.unpack_from("<d", globals_, 16)[0]),
        "stagnant_samples": _scalar(history.stagnant_samples,
                                   struct.unpack_from("<I", globals_, 0x20)[0]),
    }
    native_global_counter = scalars["global_counter"]["native"]
    scalars["relative_global_counter"] = _scalar(
        history.counter + global_counter_delta, native_global_counter)
    # The contact plane offset is a run-specific QSA control. Preserve its
    # mismatch in `scalars`, but classify numeric state and the relative
    # scheduler epoch apart from run-specific absolute controls.
    exact = (all(v["exact"] == v["components"] for v in vectors.values()) and
             all(v["exact"] for k, v in scalars.items()
                 if k not in ("plane_offset", "global_counter")))
    return {"phase": name, "counter": counter, "exact": exact,
            "vectors": vectors, "scalars": scalars}


def _rotation_comparison(folder: Path, counter: int, phase: str,
                         state, ordered_nodes: tuple) -> dict:
    cells = {tuple(cell.nodes): cell for group in state.bulk_groups for cell in group}
    if len(cells) != CELL_COUNT or len(ordered_nodes) != CELL_COUNT:
        raise ValueError("Source prepared-cell coverage")
    prefix = f"counter{counter}_{phase}"
    stage = json.loads((folder / f"{prefix}-ranges.json").read_text(encoding="utf-8"))
    state_begin = int(stage["state_begin"], 16)
    chunks = tuple((folder / f"{prefix}_rot-{i:02d}.bin").read_bytes()
                   for i in range(CHUNKS))
    exact = 0
    maximum = 0.
    first = None
    for index, nodes in enumerate(ordered_nodes):
        cell = cells.get(nodes)
        if cell is None or len(cell.tetra_records) != 10:
            raise ValueError("Source cell topology/rotation count")
        chunk, within = divmod(index, CHUNK_CELLS)
        offset = within * CELL_PACKET_BYTES
        pointers = struct.unpack_from("<8Q", chunks[chunk], offset)
        if pointers != tuple(state_begin + node * 0xB0 for node in nodes):
            raise ValueError("Native cell topology differs from source order")
        for tetra, record in enumerate(cell.tetra_records):
            values = struct.unpack_from("<9d", chunks[chunk],
                                        offset + 64 + tetra * 72)
            for axis, (source, native) in enumerate(zip(record.rotation, values)):
                if not math.isfinite(source) or not math.isfinite(native):
                    raise ValueError("Nonfinite persisted rotation")
                if _same_binary64(source, native):
                    exact += 1
                else:
                    maximum = max(maximum, abs(source - native))
                    if first is None:
                        first = {"cell": index, "tetra": tetra, "axis": axis,
                                 "source": source, "native": native}
    return {"exact": exact, "components": CELL_COUNT * 10 * 9,
            "max_abs": maximum, "first_mismatch": first}


def _first_field(row: dict) -> str | None:
    if "rotations" in row and row["rotations"]["exact"] != row["rotations"]["components"]:
        return "rotations"
    for name, value in row["vectors"].items():
        if value["exact"] != value["components"]:
            return name
    for name, value in row["scalars"].items():
        if name in ("plane_offset", "global_counter"):
            continue
        if not value["exact"]:
            return name
    return None


def _native_capture(folder: Path, tgm: Path):
    folder = Path(folder)
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    validate_bulk_idle(before, before["pid"])
    observed = validate_capture(folder, before)
    saved = json.loads((folder / "observation.json").read_text(encoding="utf-8"))
    manifest_raw = (folder / "manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    compact = probe_record(tgm)
    # Locate the checked-in hook through this module, independent of output path.
    template = Path(__file__).with_name("capture_rf2_sport_case5_111.js")
    cfg = {"base": before["loaded_image_base"], "qsa": before["qsa"],
           "controller": before["controller"], "nodes": NODES, "layers": 2,
           "sections": 122, "axes": [AXES["GaugePressure"],
                                      AXES["CarcassTemperature"],
                                      AXES["RotationSquared"]],
           "compact_hex": compact.hex(), "counters": COUNTERS}
    script = template.read_text(encoding="utf-8").replace(
        "const cfg=CONFIG", "const cfg=" + json.dumps(cfg), 1)
    expected_hashes = {row["phase"]: row["sha256"]
                       for pair in observed["pairs"] for row in pair["phases"]}
    rotation_hashes = {item["name"]: item["sha256"]
                       for pair in observed["pairs"] for group in pair["rotations"]
                       for item in group}
    if (saved != observed or manifest.get("source_sha256") != EXE_SHA or
            before.get("source_sha256") != EXE_SHA or
            manifest.get("tgm_sha256") != PROBE_SHA or
            before.get("tgm_sha256") != PROBE_SHA or
            manifest.get("script_sha256") != digest(script.encode()) or
            manifest.get("compact_lookup_sha256") != digest(compact) or
            manifest.get("counters") != list(COUNTERS) or
            manifest.get("phase_sha256") != expected_hashes or
            manifest.get("rotation_sha256") != rotation_hashes or
            digest(tgm.read_bytes()) != PROBE_SHA):
        raise ValueError("Native midpoint manifest/identity differs")
    return before, manifest, digest(manifest_raw)


def _kernel(dll: Path, proof_path: Path) -> NativeHexForce:
    kernel = NativeHexForce(dll)
    proof = json.loads(proof_path.read_text(encoding="utf-8"))
    cases = proof.get("cases", [])
    if (proof.get("all_exact") is not True or len(cases) != 2 or
            [c.get("case") for c in cases] !=
            ["case5_start_counter0", "native_seed_counter512"] or
            not all(c.get("full_step_bitwise_exact") is True and
                    c.get("refresh_rotations") is True for c in cases) or
            proof.get("dll_sha256") != kernel.build_report["output_sha256"] or
            proof.get("source_sha256") != kernel.build_report["source_sha256"] or
            proof.get("tgm_sha256") != PROBE_SHA):
        raise ValueError("Native bulk DLL parity proof differs")
    return kernel


def compare(midpoint: Path, source32: Path, start: Path, anchor512: Path,
            tgm: Path, dll: Path, parity_report: Path,
            *, deadline_seconds: float = 1800.,
            ui_refresh_after_counter: int | None = None) -> dict:
    if not 1 <= deadline_seconds <= 7200:
        raise ValueError("Bounded deadline required")
    if ui_refresh_after_counter not in (None, 99):
        raise ValueError("Only the observed post-99 UI boundary may be probed")
    started = monotonic()
    midpoint, source32, start, anchor512, tgm = map(
        Path, (midpoint, source32, start, anchor512, tgm))
    before, _, midpoint_manifest_sha = _native_capture(midpoint, tgm)
    start_before, start_manifest, phases = _start(start)
    anchor_before, anchor_manifest, _, _ = _target(anchor512)
    if (len({before["pid"], start_before["pid"], anchor_before["pid"]}) != 3 or
            start_manifest["source_sha256"] != EXE_SHA or
            anchor_manifest["source_sha256"] != EXE_SHA or
            start_manifest["tgm_sha256"] != PROBE_SHA or
            anchor_manifest["tgm_sha256"] != PROBE_SHA):
        raise ValueError("Distinct native run/fixture identities required")
    controls = _controls(phases["step_entry"]["qsa_header"], start_before)
    midpoint_controls = _controls((midpoint / "counter97_scheduled.bin").read_bytes()[:0x2a0],
                                  before)
    stable = ("carcass_temperature_k", "plane_normal",
              "outer_pressure_pa", "gas", "tension_fraction",
              "compression_fraction", "transition_blend", "angular_speed_rad_s",
              "selected_force", "selected_torque", "patch_force",
              "width_parameter", "step_factor", "time_scale_s", "goal_load_n")
    if any(controls[key] != midpoint_controls[key] for key in stable):
        raise ValueError("Native midpoint controls differ from source start")
    cross_run_plane_offset = {
        "source_start": controls["plane_offset"],
        "native_counter97": midpoint_controls["plane_offset"],
        "binary64_exact": _same_binary64(controls["plane_offset"],
                                         midpoint_controls["plane_offset"]),
        "delta_m": midpoint_controls["plane_offset"] - controls["plane_offset"],
    }
    controls["step_counter"] = 0xffffffff
    prepared = prepare_source_state(load_tgm(tgm).require_valid(), controls)
    template = replace(prepared.state, forces=((0., 0., 0.),) * STATE_COUNT)
    kernel = _kernel(Path(dll), Path(parity_report))
    control_sha = digest(json.dumps(controls, sort_keys=True, separators=(",", ":"),
                                    allow_nan=False).encode("utf-8"))
    provenance = {
        "source_exe_sha256": EXE_SHA, "tgm_sha256": PROBE_SHA,
        "start_manifest_sha256": digest((start / "manifest.json").read_bytes()),
        "target_manifest_sha256": digest((anchor512 / "manifest.json").read_bytes()),
        "controls_sha256": control_sha,
        "replay_source_sha256": source_digest(ROOT),
        "bulk_dll_sha256": kernel.build_report["output_sha256"],
        "bulk_parity_sha256": digest(Path(parity_report).read_bytes()),
    }
    state, history, _, checkpoint_manifest = load_checkpoint(
        source32, template, expected_provenance=provenance)
    if state.step_counter != 32:
        raise ValueError("Require source counter-32 checkpoint")
    comparisons = []
    ordered_nodes = tuple(bulk_cells(profile_count=NODES, section_count=122,
                                     layer_count=2))
    last_exact_counter = None
    first_mismatch = None
    global_counter_delta = None
    stop_reason = "target_reached"
    total_mass = native_total_mass(state.masses)
    inputs = {**prepared.assembly_inputs, "bulk_force_kernel": kernel}
    for counter in range(33, COUNTERS[-1] + 1):
        if monotonic() - started > deadline_seconds:
            stop_reason = "deadline"
            break
        prior = state
        result = nonaxisymmetric_step(
            state, assembly_inputs=inputs, gas=prepared.gas,
            step_factor=controls["step_factor"], time_scale=controls["time_scale_s"],
            auto_damping=True, goal_load=controls["goal_load_n"],
            capture_stages=False)
        state = result.state
        if counter in COUNTERS:
            if global_counter_delta is None:
                native_counter = struct.unpack_from(
                    "<I", (midpoint / f"counter{counter}_exit.bin").read_bytes(),
                    0x2d0 - 0x30 + 0x18)[0]
                global_counter_delta = native_counter - history.counter
                if global_counter_delta % 4:
                    raise ValueError("Cross-run scheduler epoch changes sampling phase")
            row = _phase(midpoint, counter, "exit", state, history,
                         previous_forces=prior.forces,
                         global_counter_delta=global_counter_delta)
            row["rotations"] = _rotation_comparison(
                midpoint, counter, "exit", state, ordered_nodes)
            row["exact"] = row["exact"] and row["rotations"]["exact"] == row["rotations"]["components"]
            comparisons.append(row)
            if not row["exact"] and first_mismatch is None:
                first_mismatch = {"counter": counter, "phase": row["phase"],
                                  "field": _first_field(row),
                                  "interval": ([last_exact_counter, counter]
                                               if last_exact_counter is not None else None)}
        metric = completion_metric(state.forces, total_mass=total_mass,
                                   full_state_count=STATE_COUNT, section_count=122,
                                   axisymmetric=False)
        adaptive = adaptive_update(history, mean_force=metric.mean_force_norm,
                                   ramp=state.ramp,
                                   user_dt_multiplier=controls["step_factor"],
                                   round_to_int=round)
        history = adaptive.history
        state = replace(state, ramp=adaptive.ramp)
        if counter == ui_refresh_after_counter:
            state, _, _ = refresh_observation(
                state, assembly_inputs=inputs, gas=prepared.gas)
        if counter in COUNTERS:
            row = _phase(midpoint, counter, "scheduled", state, history,
                         previous_forces=prior.forces,
                         global_counter_delta=global_counter_delta)
            row["rotations"] = _rotation_comparison(
                midpoint, counter, "scheduled", state, ordered_nodes)
            row["exact"] = row["exact"] and row["rotations"]["exact"] == row["rotations"]["components"]
            comparisons.append(row)
            if not row["exact"] and first_mismatch is None:
                first_mismatch = {"counter": counter, "phase": row["phase"],
                                  "field": _first_field(row),
                                  "interval": ([last_exact_counter, counter]
                                               if last_exact_counter is not None else None)}
            if counter == 97 and not all(x["exact"] for x in comparisons[-2:]):
                return {"status": "counter97_anchor_mismatch",
                        "identity": {"midpoint_manifest_sha256": midpoint_manifest_sha,
                                     "source32_payload_sha256": checkpoint_manifest["payload_sha256"]},
                        "cross_run_plane_offset": cross_run_plane_offset,
                        "cross_run_global_counter_delta": global_counter_delta,
                        "comparisons": comparisons, "first_mismatch": first_mismatch,
                        "last_replayed_counter": 97, "stop_reason": "counter97_mismatch",
                        "limit": "Counter-97 node/rotation anchor differs; later source/native comparison withheld"}
            if all(x["exact"] for x in comparisons[-2:]):
                last_exact_counter = counter
    return {"status": "conditional_dynamic_exact_selected" if first_mismatch is None and
            stop_reason == "target_reached" else
            ("divergent" if first_mismatch else "incomplete"),
            "identity": {"midpoint_manifest_sha256": midpoint_manifest_sha,
                         "midpoint_pid": before["pid"],
                         "start_manifest_sha256": provenance["start_manifest_sha256"],
                         "anchor_manifest_sha256": provenance["target_manifest_sha256"],
                         "source32_payload_sha256": checkpoint_manifest["payload_sha256"],
                         "source_digest": provenance["replay_source_sha256"],
                         "dll_sha256": provenance["bulk_dll_sha256"]},
            "comparisons": comparisons, "first_mismatch": first_mismatch,
            "cross_run_plane_offset": cross_run_plane_offset,
            "cross_run_global_counter_delta": global_counter_delta,
            "last_exact_selected_counter": last_exact_counter,
            "last_replayed_counter": state.step_counter,
            "ui_refresh_after_counter": ui_refresh_after_counter,
            "ui_refresh_source_sha256": (digest((ROOT / "tyres/reconstruction/qsa_relaxation_driver.py").read_bytes())
                                          if ui_refresh_after_counter is not None else None),
            "stop_reason": stop_reason, "elapsed_seconds": monotonic()-started,
            "limit": "Only five selected native counters; rotation source parity evaluated at every selected exit/scheduled phase, not intervening steps. Dynamic exactness excludes separately reported cross-run plane_offset and absolute global-counter epoch; later parity is conditional on those control variances."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("midpoint", type=Path)
    parser.add_argument("source32", type=Path)
    parser.add_argument("start", type=Path)
    parser.add_argument("anchor512", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("bulk_dll", type=Path)
    parser.add_argument("parity_report", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--deadline-seconds", type=float, default=1800.)
    parser.add_argument("--ui-refresh-after-counter", type=int, choices=[99])
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.midpoint, args.source32, args.start, args.anchor512,
                     args.tgm, args.bulk_dll, args.parity_report,
                     deadline_seconds=args.deadline_seconds,
                     ui_refresh_after_counter=args.ui_refresh_after_counter)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n",
                        encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("status", "first_mismatch",
                                               "last_replayed_counter", "stop_reason")},
                     indent=2))


if __name__ == "__main__":
    main()
