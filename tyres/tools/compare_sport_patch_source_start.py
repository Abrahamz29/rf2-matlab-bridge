"""Compare a TGM-built Sport225 Patch start and first force to native case 5.

The native case-5 controls are explicit oracle inputs. This does not replay
the four preceding structural cases or the 538-step contact trajectory.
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

from compare_sport_patch_first_force import _phase, _vectors
from capture_rf2_sport_patch_step import PHASES, STATE_COUNT
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.qsa_step import nonaxisymmetric_step
from tyres.reconstruction.tgm_input import load_tgm


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _equal(left, right) -> dict:
    if len(left) != len(right):
        raise ValueError("Native/source vector count differs")
    count = 0
    maximum = 0.0
    first = None
    for i, (a, b) in enumerate(zip(left, right)):
        if len(a) != len(b):
            raise ValueError("Native/source row width differs")
        for j, (x, y) in enumerate(zip(a, b)):
            if struct.pack("<d", x) == struct.pack("<d", y):
                count += 1
            elif first is None:
                first = {"node": i, "axis": j, "source": x, "native": y}
            maximum = max(maximum, abs(x-y))
    return {"exact": count, "components": sum(len(row) for row in left),
            "max_abs": maximum, "first_mismatch": first}


def compare(folder: Path, tgm: Path) -> dict:
    folder, tgm = Path(folder), Path(tgm)
    before = json.loads((folder/"before.json").read_text(encoding="utf-8"))
    manifest_raw = (folder/"manifest.json").read_bytes()
    manifest = json.loads(manifest_raw)
    observations = json.loads((folder/"observation.json").read_text(encoding="utf-8"))["phases"]
    if (len(observations) != len(PHASES) or _sha(tgm.read_bytes()) != PROBE_SHA or
            manifest["tgm_sha256"] != PROBE_SHA or
            before["source_sha256"] != manifest["source_sha256"]):
        raise ValueError("Exact Sport source and phase identity required")
    phases = {name: _phase(folder, name, before, manifest, obs)[1]
              for name, obs in zip(PHASES, observations)}
    if phases["step_entry"]["states"] != phases["force_entry"]["states"]:
        raise ValueError("Native first-step state changed before force call")
    header = phases["step_entry"]["qsa_header"]
    state_bytes = phases["step_entry"]["states"]
    if (struct.unpack_from("<I", header, 4)[0] != 0xffffffff or
            struct.unpack_from("<II", header, 0x118) != (2, 122) or
            struct.unpack_from("<3d", header, 0x70) != (0., 1., 0.) or
            struct.unpack_from("<d", header, 0x48)[0] != 335425.):
        raise ValueError("Native first Patch condition differs")
    native_position = _vectors(state_bytes, 0x30)
    native_velocity = _vectors(state_bytes, 0x18)
    native_force = _vectors(state_bytes, 0)
    native_mass = tuple((struct.unpack_from("<d", state_bytes, i*0xb0+0x48)[0],)
                        for i in range(STATE_COUNT))
    zeros = ((0., 0., 0.),) * STATE_COUNT
    if _equal(native_force, zeros)["exact"] != STATE_COUNT*3:
        raise ValueError("Native Patch initializer must have zero forces")
    controls = {
        "carcass_temperature_k": struct.unpack_from("<d", header, 0x60)[0],
        "anchor_stiffness": "source_ring_and_rim", "plane_stiffness": "source_tread",
        "plane_normal": [0., 1., 0.],
        "plane_offset": struct.unpack_from("<d", header, 0x88)[0],
        "outer_pressure_pa": struct.unpack_from("<d", header, 0x38)[0],
        "gas": {"fixed_pressure": True,
                "pressure_pa": struct.unpack_from("<d", header, 0x48)[0],
                "moles": before["settings_f64"]["0x50"],
                "temperature_k": before["settings_f64"]["0x58"],
                "rim_volume": before["settings_f64"]["0x120"]},
        "tension_fraction": struct.unpack_from("<d", header, 0x130)[0],
        "compression_fraction": struct.unpack_from("<d", header, 0x138)[0],
        "transition_blend": struct.unpack_from("<d", header, 0x140)[0],
        "target_x": 0., "target_z": 0., "angular_speed_rad_s": 0.,
        "rotational_blend": 0., "selected_force": [0., 0., 0.],
        "selected_torque": [0., 0., 0.], "reference_geometry": False,
        "patch_force": [0., 0.], "width_parameter": -1.,
        "ramp": struct.unpack_from("<d", header, 0x18)[0],
        "step_counter": 0xffffffff,
        "damping": struct.unpack_from("<d", header, 0x28)[0],
        "step_factor": struct.unpack_from("<d", header, 0x10)[0],
        "time_scale_s": struct.unpack_from("<d", header, 0x8)[0],
        "auto_damping": True,
        "goal_load_n": struct.unpack_from("<d", header, 0x90)[0],
    }
    model = load_tgm(tgm).require_valid()
    prepared = prepare_source_state(model, controls)
    if len(prepared.state.positions) != STATE_COUNT:
        raise ValueError("Source state node count differs")
    start = replace(prepared.state, forces=zeros)
    first = nonaxisymmetric_step(start, assembly_inputs=prepared.assembly_inputs,
                                 gas=prepared.gas, step_factor=controls["step_factor"],
                                 time_scale=controls["time_scale_s"],
                                 auto_damping=True, goal_load=controls["goal_load_n"],
                                 capture_stages=False)
    result = {"identity": {"manifest_sha256": _sha(manifest_raw),
                           "source_sha256": manifest["source_sha256"],
                           "tgm_sha256": PROBE_SHA},
              "controls": controls,
              "start": {"positions": _equal(start.positions, native_position),
                        "velocities": _equal(start.velocities, native_velocity),
                        "masses": _equal(tuple((x,) for x in start.masses), native_mass),
                        "forces_after_native_reset": _equal(start.forces, native_force),
                        "generic_bootstrap_forces": _equal(prepared.state.forces, native_force)},
              "first_step": {"force_exit": _equal(first.state.forces,
                                                   _vectors(phases["force_exit"]["states"], 0)),
                             "ramp": first.state.ramp,
                             "damping": first.state.damping,
                             "dt_s": first.effective_dt,
                             "refresh_rotations": first.refresh_rotations},
              "limit": "Native case-5 ramp/damping/plane/pressure supplied; no preceding-case or multistep scheduler replay"}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output path required")
    result = compare(args.capture, args.tgm)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps({"start": result["start"], "first_step": result["first_step"]}, indent=2))


if __name__ == "__main__":
    main()
