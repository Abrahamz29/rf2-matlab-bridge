"""Bounded native-seeded Sport225 Patch trajectory from step 512 to 538.

Only the step-512 node state and native case controls are seeds. Prepared
static cells are rebuilt from the exact TGM. The target is an independent
native step-538 run; this does not reproduce preceding structural cases.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from capture_rf2_sport_patch_rotation_refresh import validate_packets as validate_512
from capture_rf2_sport_patch_bulk_history import validate_packets as validate_538
from compare_sport_patch_source_start import _equal
from compare_sport_patch_first_force import _vectors
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.qsa_step import nonaxisymmetric_step
from tyres.reconstruction.tgm_input import load_tgm

COUNT = 11956
CELL_COUNT = 5856
CELL_STRIDE = 0xbf8
CHUNKS = 12


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _folder(folder: Path, validator):
    before = json.loads((folder/"before.json").read_text(encoding="utf-8"))
    manifest = json.loads((folder/"manifest.json").read_text(encoding="utf-8"))
    observed = validator(folder, before)
    saved = json.loads((folder/"observation.json").read_text(encoding="utf-8"))
    if (saved != observed or
            manifest["packet_sha256"] != {p["name"]: p["sha256"] for p in observed["packets"]} or
            manifest["source_sha256"] != before["source_sha256"] or
            manifest["tgm_sha256"] != before["tgm_sha256"]):
        raise ValueError("Native packet/manifest identity differs")
    return before, manifest


def _rotations(folder: Path) -> bytes:
    raw = b"".join((folder/f"cells-{i:02d}.bin").read_bytes() for i in range(CHUNKS))
    if len(raw) != CELL_COUNT*CELL_STRIDE:
        raise ValueError("Native cell vector length")
    out = bytearray()
    for c in range(CELL_COUNT):
        for t in range(10):
            offset = c*CELL_STRIDE + 0x108 + t*0x118
            out += raw[offset:offset+0x48]
    return bytes(out)


def _controls(header: bytes, before: dict) -> dict:
    double = lambda off: struct.unpack_from("<d", header, off)[0]
    if (struct.unpack_from("<II", header, 0x118) != (2, 122) or
            struct.unpack_from("<3d", header, 0x70) != (0., 1., 0.) or
            header[0] != 0 or header[0x20] != 1 or header[0x40] != 1 or
            any(struct.unpack_from("<d", header, off)[0] != 0. for off in
                (0x98, 0xa0, 0xc8, 0xd0, 0xd8, 0xe0, 0xe8, 0x268)) or
            struct.unpack_from("<I", header, 0x258)[0] != 5):
        raise ValueError("Native Patch full-mode controls")
    return dict(carcass_temperature_k=double(0x60),
                anchor_stiffness="source_ring_and_rim", plane_stiffness="source_tread",
                plane_normal=[0., 1., 0.], plane_offset=double(0x88),
                outer_pressure_pa=double(0x38),
                gas=dict(fixed_pressure=True, pressure_pa=double(0x48),
                         moles=before["settings_f64"]["0x50"],
                         temperature_k=before["settings_f64"]["0x58"],
                         rim_volume=before["settings_f64"]["0x120"]),
                tension_fraction=double(0x130), compression_fraction=double(0x138),
                transition_blend=double(0x140), target_x=0., target_z=0.,
                angular_speed_rad_s=double(0x68), rotational_blend=0.,
                selected_force=[0., 0., 0.], selected_torque=[0., 0., 0.],
                reference_geometry=False, patch_force=list(struct.unpack_from("<2d", header, 0xb8)),
                width_parameter=double(0xb0), ramp=double(0x18),
                step_counter=511, damping=double(0x28), step_factor=double(0x10),
                time_scale_s=double(0x8), auto_damping=True, goal_load_n=double(0x90))


def compare(source_512: Path, target_538: Path, tgm: Path) -> dict:
    source_512, target_538, tgm = Path(source_512), Path(target_538), Path(tgm)
    before512, manifest512 = _folder(source_512, validate_512)
    before538, manifest538 = _folder(target_538, validate_538)
    if (before512["pid"] == before538["pid"] or
            manifest512["source_sha256"] != manifest538["source_sha256"] or
            manifest512["tgm_sha256"] != manifest538["tgm_sha256"] or
            _sha(tgm) != manifest512["tgm_sha256"] or
            manifest512["step"] != 512 or manifest538["step"] != 538):
        raise ValueError("Distinct matched native runs and source TGM required")
    rotation512 = _rotations(source_512)
    rotation538 = _rotations(target_538)
    if rotation512 != rotation538:
        raise ValueError("Cross-run rotation history differs; no valid 512→538 bridge")
    raw512 = (source_512/"pre.bin").read_bytes()
    raw512_post = (source_512/"post.bin").read_bytes()
    raw538 = (target_538/"pre.bin").read_bytes()
    raw538_post = (target_538/"post.bin").read_bytes()
    h512, s512 = raw512[:0x2a0], raw512[0x2a0:]
    h538, s538 = raw538[:0x2a0], raw538[0x2a0:]
    c512 = _controls(h512, before512)
    c538 = _controls(h538, before538)
    stable = ("carcass_temperature_k", "plane_normal", "plane_offset", "outer_pressure_pa",
              "gas", "tension_fraction", "compression_fraction", "transition_blend",
              "angular_speed_rad_s", "selected_force", "selected_torque",
              "patch_force", "width_parameter", "step_factor", "time_scale_s", "goal_load_n")
    if any(c512[k] != c538[k] for k in stable):
        raise ValueError("Cross-run Patch operating controls differ")
    if c512["ramp"] != 1. or c538["ramp"] != 1.:
        raise ValueError("Native ramp not saturated at both boundaries")
    if (struct.unpack_from("<I", h512, 4)[0] != 512 or
            struct.unpack_from("<I", h538, 4)[0] != 538):
        raise ValueError("Expected native step counters")
    model = load_tgm(tgm).require_valid()
    prepared = prepare_source_state(model, c512)
    mass512 = tuple((struct.unpack_from("<d", s512, i*0xb0+0x48)[0],) for i in range(COUNT))
    mass538 = tuple((struct.unpack_from("<d", s538, i*0xb0+0x48)[0],) for i in range(COUNT))
    source_mass = tuple((x,) for x in prepared.state.masses)
    if (_equal(source_mass, mass512)["exact"] != COUNT or
            _equal(source_mass, mass538)["exact"] != COUNT):
        raise ValueError("TGM-built masses differ from native state")
    # At 0ba210 entry the caller already saved prior forces at node+0x98 and
    # advanced QSA+4 to 512. Reconstruct the preceding StepState counter 511.
    state = replace(prepared.state, positions=_vectors(s512, 0x30),
                    velocities=_vectors(s512, 0x18), forces=_vectors(s512, 0x98),
                    masses=prepared.state.masses)
    first_bulk = None
    for counter in range(512, 539):
        result = nonaxisymmetric_step(state, assembly_inputs=prepared.assembly_inputs,
                                     gas=prepared.gas, step_factor=c512["step_factor"],
                                     time_scale=c512["time_scale_s"], auto_damping=True,
                                     goal_load=c512["goal_load_n"],
                                     capture_stages=counter in (512, 538))
        if counter == 512:
            first_bulk = _equal(result.assembly.stages["bulk_color_7"],
                                _vectors(raw512_post[0x2a0:], 0))
        if counter == 537:
            pre538 = {"positions": _equal(result.state.positions, _vectors(s538, 0x30)),
                      "velocities": _equal(result.state.velocities, _vectors(s538, 0x18)),
                      "previous_forces": _equal(result.state.forces, _vectors(s538, 0x98)),
                      "ramp": [result.state.ramp, c538["ramp"]],
                      "damping": [result.state.damping, c538["damping"]],
                      "plane_offset": [result.state.plane_offset, c538["plane_offset"]]}
        if counter == 538:
            bulk538 = _equal(result.assembly.stages["bulk_color_7"],
                             _vectors(raw538_post[0x2a0:], 0))
        state = result.state
    return {"identity": {"source_exe_sha256": manifest512["source_sha256"],
                         "tgm_sha256": manifest512["tgm_sha256"],
                         "step512_manifest_sha256": _sha(source_512/"manifest.json"),
                         "step538_manifest_sha256": _sha(target_538/"manifest.json"),
                         "cross_run_rotation_doubles_exact": len(rotation512)//8},
            "first_step512_post_bulk": first_bulk,
            "before_step538": pre538,
            "step538_post_bulk": bulk538,
            "limits": "Native step-512 dynamic seed and case controls; no preceding-case or scheduler-history replay"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_512", type=Path)
    parser.add_argument("target_538", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.source_512, args.target_538, args.tgm)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("first_step512_post_bulk", "before_step538",
                                                "step538_post_bulk")}, indent=2))


if __name__ == "__main__":
    main()
