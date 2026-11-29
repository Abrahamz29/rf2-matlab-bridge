"""Replay the first captured full-state Fy step from the identical native state.

The native packet supplies positions, velocities, history, per-profile links and
controls. Static bulk material cells are rebuilt from the hashed source TGM.
This is a phase comparison, not a complete QSA or 6x6 matrix verification.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/reconstruction")]
from tgm_input import load_tgm
from tyres.reconstruction.qsa_preparation import source_bulk_groups
from tyres.reconstruction.qsa_step import GasSettings, StepState, nonaxisymmetric_step
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update
from tyres.reconstruction.qsa_convergence import completion_metric
from capture_rf2_fy_trajectory import validate_directory as validate_legacy_directory
from capture_rf2_fy_divergence import validate_directory as validate_divergence_directory

PHASE_BY_STEP = {1: "after1", 4: "after4", 5: "after5", 8: "after8",
                 16: "after16", 24: "after24", 32: "after32"}


def validate_capture(folder: Path, before: dict) -> set[int]:
    """Validate one complete native capture and return its measured endpoints."""
    if (folder / "after5-ranges.json").exists():
        validate_divergence_directory(folder, before)
        return set(PHASE_BY_STEP)
    validate_legacy_directory(folder, before)
    return {1, 4, 32}


def read_phase(folder: Path, phase: str):
    meta = json.loads((folder / f"{phase}-ranges.json").read_text(encoding="utf-8"))
    raw = (folder / f"{phase}.bin").read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta["sha256"] or len(raw) != meta["total_bytes"]:
        raise ValueError(f"{phase} raw packet hash/size mismatch")
    ranges = {}
    for item in meta["ranges"]:
        start = item["offset"]
        ranges[item["label"]] = raw[start:start + item["size"]]
    h = ranges["qsa_header"]
    states = ranges["states"]
    if len(h) != 0x2a0 or len(states) % 0xb0:
        raise ValueError("Unexpected QSA/state dimensions")
    count = len(states) // 0xb0
    rows = [struct.unpack_from("<10d", states, i * 0xb0) for i in range(count)]
    old = [struct.unpack_from("<3d", states, i * 0xb0 + 0x98) for i in range(count)]
    return meta, h, rows, old, ranges


def vector_difference(predicted, native):
    if len(predicted) != len(native):
        raise ValueError("Different vector counts")
    errors = [math.sqrt(sum((x-y)**2 for x, y in zip(a, b))) for a, b in zip(predicted, native)]
    return {"max_norm": max(errors), "rms_norm": math.sqrt(sum(e*e for e in errors)/len(errors)),
            "worst_node": max(range(len(errors)), key=errors.__getitem__),
            "exact_components": sum(x == y for a, b in zip(predicted, native) for x, y in zip(a, b)),
            "components": len(errors)*3}


def replay_steps(folder: Path, tgm: Path, steps: int = 1, *, before_step=None):
    folder, tgm = Path(folder), Path(tgm)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    before = json.loads((folder / "before.json").read_text(encoding="utf-8"))
    available_steps = validate_capture(folder, before)
    model = load_tgm(tgm).require_valid()
    if model.sha256 != manifest["tgm_sha256"] or before["source_sha256"] != manifest["source_sha256"]:
        raise ValueError("TGM hash differs from capture")
    start, h, rows, _, ranges = read_phase(folder, "start")
    phase = PHASE_BY_STEP.get(steps)
    if steps not in available_steps:
        raise ValueError(f"Target step {steps} absent from validated native capture")
    after, h1, rows1, old1, r1 = read_phase(folder, phase)
    if (start["ordinal"], after["ordinal"]) != (0, steps) or len(rows) != len(rows1):
        raise ValueError("Nonadjacent or changing trajectory")
    n = len(rows)
    sections = struct.unpack_from("<I", h, 0x11c)[0]
    layers = struct.unpack_from("<I", h, 0x118)[0]
    if (n, layers, sections) != (28980, 2, 210) or h[0] or h[0x40] != 1:
        raise ValueError("Unexpected R1 Fy geometry/mode")
    temperature = struct.unpack_from("<d", h, 0x60)[0]
    positions = tuple(tuple(row[6:9]) for row in rows)
    velocities = tuple(tuple(row[3:6]) for row in rows)
    forces = tuple(tuple(row[:3]) for row in rows)
    masses = tuple(row[9] for row in rows)
    if any(x != 0 for row in (*velocities, *forces) for x in row):
        raise ValueError("Expected zero initial motion/history")
    bulk, _ = source_bulk_groups(model, positions, temperature=temperature, sections=sections, layers=layers)
    profile = ranges["profile"]
    if len(profile) != 69*0x2d0:
        raise ValueError("Source profile length")
    inner = []
    outer = []
    anchors = []
    plane = []
    links = []
    tension, compression, blend = (struct.unpack_from("<d", h, offset)[0] for offset in (0x130,0x138,0x140))
    for i in range(69):
        off = i*0x2d0
        outer.append(struct.unpack_from("<2d", profile, off))
        # The exact inner profile is independently retained by the preflight.
        # It is geometry, not a thermal or dynamic control.
        anchors.append(struct.unpack_from("<d", profile, off+0xc8)[0])
        plane.append(struct.unpack_from("<d", profile, off+0x2c8)[0])
        row = []
        for direction in range(4):
            slot = off + 0xf8 + direction*0x38
            rest, kt, kc = struct.unpack_from("<3d", profile, slot)
            row.append(dict(rest_length=rest,tension_stiffness=kt,compression_stiffness=kc,
                            damping=struct.unpack_from("<d",profile,slot+0x20)[0],
                            bypass_transition=bool(profile[slot+0x18]),tension_fraction=tension,
                            compression_fraction=compression,blend=blend))
        links.append(tuple(row))
    inner = tuple(tuple(node["inner"]) for node in before["profile"])
    inputs = dict(inner_geometry=inner,outer_geometry=tuple(outer),layers=layers,sections=sections,
                  link_coefficients=tuple(links),anchor_stiffness=tuple(anchors),plane_stiffness=tuple(plane),
                  plane_normal=tuple(struct.unpack_from("<d",h,o)[0] for o in (0x70,0x78,0x80)),
                  outer_pressure=struct.unpack_from("<d",h,0x38)[0],
                  target_x=struct.unpack_from("<d",h,0x98)[0],target_z=struct.unpack_from("<d",h,0xa0)[0],
                  angular_speed=struct.unpack_from("<d",h,0x68)[0],rotational_blend=struct.unpack_from("<d",h,0x268)[0],
                  selected_force=struct.unpack_from("<3d",h,0xc8),selected_torque=struct.unpack_from("<3d",h,0xe0),
                  reference_geometry=bool(h[0xf8]))
    state = StepState(positions,velocities,forces,masses,bulk,
                      struct.unpack_from("<d",h,0x18)[0],struct.unpack_from("<I",h,4)[0],
                      struct.unpack_from("<d",h,0x28)[0],struct.unpack_from("<d",h,0x88)[0],
                      struct.unpack_from("<2d",h,0xb8),struct.unpack_from("<d",h,0xb0)[0])
    gas = GasSettings(True,struct.unpack_from("<d",h,0x48)[0],struct.unpack_from("<d",h,0x50)[0],
                      struct.unpack_from("<d",h,0x58)[0],struct.unpack_from("<d",h,0x120)[0])
    history = AdaptiveHistory(
        struct.unpack("<I",ranges["counter"])[0],
        struct.unpack("<d",ranges["previous_mean"])[0],
        struct.unpack("<d",ranges["previous_previous_mean"])[0],
        struct.unpack("<d",ranges["reference_mean"])[0],
        struct.unpack("<I",ranges["stagnant_samples"])[0])
    previous_assembled = forces
    refreshes = []
    for ordinal in range(1, steps + 1):
        if before_step is not None:
            before_step(ordinal, state, inputs, gas)
        previous_assembled = state.forces
        step = nonaxisymmetric_step(state,assembly_inputs=inputs,gas=gas,
                                   step_factor=struct.unpack_from("<d",h,0x10)[0],
                                   time_scale=struct.unpack_from("<d",h,8)[0],auto_damping=bool(h[0x20]),
                                   goal_load=struct.unpack_from("<d",h,0x90)[0],capture_stages=False)
        state = step.state
        refreshes.append(step.refresh_rotations)
        metric = completion_metric(state.forces,total_mass=sum(masses),full_state_count=n,
                                   section_count=sections,axisymmetric=False)
        updated = adaptive_update(history,mean_force=metric.mean_force_norm,ramp=state.ramp,
                                  user_dt_multiplier=struct.unpack_from("<d",h,0x10)[0],round_to_int=round)
        history = updated.history
        state = replace(state,ramp=updated.ramp)
    native_positions = tuple(tuple(row[6:9]) for row in rows1)
    native_velocities = tuple(tuple(row[3:6]) for row in rows1)
    native_forces = tuple(tuple(row[:3]) for row in rows1)
    native_previous = tuple(tuple(row) for row in old1)
    report = {"tgm_sha256":model.sha256,"executable_sha256":manifest["source_sha256"],
            "native_raw_sha256":{p:m["sha256"] for p,m in (("start",start),(phase,after))},
            "native_sections":sections,"native_nodes":n,"refresh_rotations":step.refresh_rotations,
            "steps":steps,"rotation_refreshes":refreshes,"effective_dt_s":step.effective_dt,
            "positions_m":vector_difference(state.positions,native_positions),
            "velocities_m_s":vector_difference(state.velocities,native_velocities),
            "assembled_forces_n":vector_difference(state.forces,native_forces),
            "native_previous_force_vs_offline_prior_n":vector_difference(native_previous,previous_assembled),
            "ramp":{"offline":state.ramp,"native":struct.unpack_from("<d",h1,0x18)[0]},
            "damping":{"offline":state.damping,"native":struct.unpack_from("<d",h1,0x28)[0]},
            "adaptive_history":{"offline":vars(history),"native":{
                key:(struct.unpack("<d",r1[key])[0] if key in ("previous_mean","previous_previous_mean","reference_mean")
                     else struct.unpack("<I",r1[key])[0]) for key in ("previous_mean","previous_previous_mean","reference_mean","counter","stagnant_samples")}},
            "limits":["Native dynamic state/profile/control values supplied", "Bulk static cells reconstructed from TGM", "Only saved native endpoints compared; no completed matrix parity"]}
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("tgm",type=Path)
    p.add_argument("--steps",type=int,choices=tuple(PHASE_BY_STEP),default=1)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    report=replay_steps(a.folder,a.tgm,a.steps)
    if a.out.exists():
        p.error("Fresh report path required")
    a.out.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2))

if __name__=="__main__":
    main()
