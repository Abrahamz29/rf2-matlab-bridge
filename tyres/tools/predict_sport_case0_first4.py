"""Bounded Sport225 structural case-0 source prediction, counters 0..3.

The native input is a virgin idle snapshot. No native integration or
completion packet is used as a seed or target.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_qsa_matrix import SOURCE_SHA as EXE_SHA
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA
from tyres.reconstruction.qsa_automated import (
    AdaptiveHistory, adaptive_update, prepare_structural_test, structural_settings,
)
from tyres.reconstruction.qsa_axisymmetric import assemble_axisymmetric, axisymmetric_step
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.tgm_input import load_tgm

COUNT = 11956
SECTIONS = 122
ACTIVE = 98


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _packed_vectors(vectors) -> bytes:
    return b"".join(struct.pack("<3d", *row) for row in vectors)


def _same_vectors(source, native: list[dict], field: str) -> dict:
    exact = sum(struct.pack("<3d", *row) == struct.pack("<3d", *entry[field])
                for row, entry in zip(source, native))
    return {"exact_rows": exact, "total_rows": len(native)}


def _settings(snapshot: dict, total_mass: float, axes: dict) -> dict:
    values = snapshot["settings_f64"]
    get = lambda offset: values[f"0x{offset:x}"]
    if (snapshot["settings_u8"]["0x40"] != 1 or
            [get(x) for x in (0x70, 0x78, 0x80)] != [0., 1., 0.] or
            get(0x90) != -1. or get(0x68) != 0. or
            get(0x48) != 251325. or get(0x60) != 298.15):
        raise ValueError("Unexpected Sport225 virgin one-point condition")
    base = {
        "carcass_temperature_k": get(0x60),
        "anchor_stiffness": "source_ring_and_rim",
        "plane_stiffness": "source_tread",
        "plane_normal": [0., 1., 0.],
        "plane_offset": get(0x88),
        "outer_pressure_pa": get(0x38),
        "gas": {"fixed_pressure": True, "pressure_pa": get(0x48),
                "moles": get(0x50), "temperature_k": get(0x58),
                "rim_volume": get(0x120)},
        "tension_fraction": get(0x130),
        "compression_fraction": get(0x138),
        "transition_blend": get(0x140),
        "target_x": get(0x98), "target_z": get(0xa0),
        "angular_speed_rad_s": get(0x68), "rotational_blend": get(0x268),
        "selected_force": [get(x) for x in (0xc8, 0xd0, 0xd8)],
        "selected_torque": [get(x) for x in (0xe0, 0xe8, 0xf0)],
        "reference_geometry": False,
        "patch_force": [get(0xb8), get(0xc0)],
        "width_parameter": get(0xb0),
        "ramp": get(0x18), "step_counter": 0xffffffff,
        "damping": get(0x28), "step_factor": get(0x10),
        "time_scale_s": get(0x8), "auto_damping": True,
        "goal_load_n": get(0x90),
    }
    if any(len(axes[key]) != 1 for key in
           ("GaugePressure", "CarcassTemperature", "RotationSquared")):
        raise ValueError("Sport225 one-point TGM axes required")
    settings, axisymmetric = structural_settings(
        base, test_index=0, total_mass=total_mass,
        gauge_pressure=axes["GaugePressure"][0],
        temperature=axes["CarcassTemperature"][0],
        rotation_squared=axes["RotationSquared"][0])
    if not axisymmetric or any(settings[k] != base[k] for k in (
            "plane_normal", "plane_offset",
            "outer_pressure_pa", "target_x", "target_z", "width_parameter",
            "selected_force", "selected_torque", "ramp", "damping")):
        raise ValueError("Structural case-0 settings differ from virgin snapshot")
    return settings


def prepare_case0_entry(prepared):
    """Recompute twice before the first integration, as observed at entry.

    Both calls use the TGM grid condition and leave positions/velocities alone.
    The exact UI callers remain unobserved; this reproduces their force effect.
    """
    state = prepared.state
    magnitudes = prepared.plane_magnitudes
    for _ in range(2):
        assembly = assemble_axisymmetric(
            state.positions, state.velocities, state.masses,
            bulk_groups=state.bulk_groups, plane_offset=state.plane_offset,
            patch_force=state.patch_force, width_parameter=state.width_parameter,
            inner_pressure=prepared.gas.pressure_pa, refresh_rotations=False,
            capture_stages=False, existing_forces=state.forces,
            existing_plane_magnitudes=magnitudes, **prepared.assembly_inputs)
        state = replace(state, forces=assembly.forces,
                        bulk_groups=assembly.bulk_groups)
        magnitudes = assembly.plane_magnitudes
    return state, magnitudes


def predict(before_path: Path, tgm_path: Path, *, deadline_seconds: float = 120.,
            boundary_hook=None) -> dict:
    if not 1. <= deadline_seconds <= 120.:
        raise ValueError("Bounded first-four-step deadline required")
    started = monotonic()
    before_path, tgm_path = Path(before_path), Path(tgm_path)
    before_raw, tgm_raw = before_path.read_bytes(), tgm_path.read_bytes()
    before = json.loads(before_raw)
    if (_sha(tgm_raw) != PROBE_SHA or before["tgm_sha256"] != PROBE_SHA or
            before["source_sha256"] != EXE_SHA or
            (before["nodes"], before["layers"], before["sections"]) != (49, 2, SECTIONS) or
            before["step_counter"] != 0xffffffff or any(before["ui_flags"].values()) or
            len(before["states"]) != COUNT):
        raise ValueError("Native idle source/fixture gate")
    scheduler = before["automatic_scheduler"]
    zero = {"previous_mean": 0., "previous_previous_mean": 0.,
            "reference_mean": 0., "counter": 0, "stagnant_samples": 0}
    if (not scheduler["adaptive_history_stable"] or
            scheduler["before"]["adaptive_history"] != zero or
            scheduler["after"]["adaptive_history"] != zero):
        raise ValueError("Virgin adaptive history required")
    model = load_tgm(tgm_path).require_valid()
    total_mass = before["total_mass"]
    settings = _settings(before, total_mass, model.axes)
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    state = prepared.state
    native = before["states"]
    start = {"positions": _same_vectors(state.positions, native, "position"),
             "velocities": _same_vectors(state.velocities, native, "velocity"),
             "forces": _same_vectors(state.forces, native, "force"),
             "masses_exact": sum(struct.pack("<d", a) == struct.pack("<d", b["mass"])
                                 for a, b in zip(state.masses, native)),
             "total_mass_exact": struct.pack("<d", native_total_mass(state.masses)) ==
             struct.pack("<d", total_mass)}
    if (any(start[name]["exact_rows"] != COUNT for name in
            ("positions", "velocities", "forces")) or
            start["masses_exact"] != COUNT or not start["total_mass_exact"]):
        raise ValueError("TGM case-0 start differs from native idle state")
    history = AdaptiveHistory(0, 0., 0., 0., 0)
    state, plane_magnitudes = prepare_case0_entry(prepared)
    if boundary_hook is not None:
        boundary_hook("case0_start", state, history, None)
    rows = []
    for counter in range(4):
        if monotonic() - started > deadline_seconds:
            raise TimeoutError("Sport225 first-four-step deadline")
        step = axisymmetric_step(
            state, assembly_inputs=prepared.assembly_inputs, gas=prepared.gas,
            step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
            previous_plane_magnitudes=plane_magnitudes, auto_damping=True,
            goal_load=settings["goal_load_n"], capture_stages=False,
            _validated=counter > 0)
        state = step.state
        plane_magnitudes = step.assembly.plane_magnitudes
        if boundary_hook is not None and counter in (0, 3):
            boundary_hook(f"case0_counter{counter}_exit", state, history,
                          step.previous_forces)
        metric = completion_metric(state.forces[:ACTIVE], total_mass=total_mass,
                                   full_state_count=COUNT, section_count=SECTIONS,
                                   axisymmetric=True)
        observation = adaptive_update(
            history, mean_force=metric.mean_force_norm, ramp=state.ramp,
            user_dt_multiplier=settings["step_factor"], round_to_int=round)
        history = observation.history
        state = replace(state, ramp=observation.ramp)
        if boundary_hook is not None and counter in (0, 3):
            boundary_hook(f"case0_counter{counter}_scheduled", state, history,
                          step.previous_forces)
        rows.append({
            "counter": counter,
            "positions_sha256": _sha(_packed_vectors(state.positions)),
            "velocities_sha256": _sha(_packed_vectors(state.velocities)),
            "forces_sha256": _sha(_packed_vectors(state.forces)),
            "active_forces_sha256": _sha(_packed_vectors(state.forces[:ACTIVE])),
            "ramp": state.ramp, "damping": state.damping,
            "plane_offset": state.plane_offset,
            "mean_force_norm": metric.mean_force_norm,
            "completion_percent": metric.progress_percent,
            "sampled": observation.sampled,
            "adaptive_history": asdict(history),
            "refresh_rotations": step.refresh_rotations,
        })
    return {
        "identity": {"source_sha256": EXE_SHA, "tgm_sha256": PROBE_SHA,
                     "before_sha256": _sha(before_raw)},
        "start": start, "cases": rows,
        "elapsed_seconds": monotonic() - started,
        "scope": "TGM-built virgin case-0 source trajectory, counters 0..3; no native integration or completion oracle",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--deadline-seconds", type=float, default=120.)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = predict(args.before, args.tgm, deadline_seconds=args.deadline_seconds)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"start": result["start"],
                      "cases": [{"counter": x["counter"],
                                 "adaptive_history": x["adaptive_history"],
                                 "sampled": x["sampled"]}
                                for x in result["cases"]]}, indent=2))


if __name__ == "__main__":
    main()
