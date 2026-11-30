"""Conditional Case-1 initializer comparison seeded by native Case-0 controls.

This is a transition diagnostic, not an independent Case-0 source replay.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct

from compare_sport_case1_entry_candidates import _native, _scalar, _scalars, _vectors
from predict_sport_case0_first4 import _settings
from solve_sport_case0_bounded import BEFORE, BEFORE_SHA, EXE_SHA, PROBE_SHA
from capture_rf2_qsa_matrix import digest
from tyres.reconstruction.qsa_automated import prepare_structural_test, structural_settings
from tyres.reconstruction.tgm_input import load_tgm


def compare(folder: Path, tgm: Path) -> dict:
    native_before, observed, raw, before_sha, manifest_sha = _native(folder, tgm)
    source_before_raw = BEFORE.read_bytes()
    source_before = json.loads(source_before_raw)
    model = load_tgm(tgm).require_valid()
    if (digest(source_before_raw) != BEFORE_SHA or model.sha256 != PROBE_SHA or
            source_before["source_sha256"] != EXE_SHA or
            source_before["total_mass"] != native_before["total_mass"]):
        raise ValueError("Virgin TGM/source/native identity differs")
    case0_raw = (folder / "case0-success.bin").read_bytes()
    settings0 = _settings(source_before, source_before["total_mass"], model.axes)
    condition = dict(gauge_pressure=model.axes["GaugePressure"][0],
                     temperature=model.axes["CarcassTemperature"][0],
                     rotation_squared=model.axes["RotationSquared"][0])
    settings1, symmetric = structural_settings(
        settings0, test_index=1, total_mass=source_before["total_mass"], **condition)
    if not symmetric:
        raise ValueError("Case 1 must be symmetric")
    settings1.update(ramp=struct.unpack_from("<d", case0_raw, 0x18)[0],
                     damping=struct.unpack_from("<d", case0_raw, 0x28)[0])
    prepared = prepare_structural_test(model, settings1, axisymmetric=True)
    state = prepared.state
    fields = {"position": _vectors(state.positions, raw, 0x30),
              "velocity": _vectors(state.velocities, raw, 0x18),
              "mass": _scalars(state.masses, raw, 0x48),
              "force": _vectors(state.forces, raw, 0x00),
              "contact_magnitude": _scalars(prepared.plane_magnitudes, raw, 0x90)}
    controls = {"ramp": _scalar(state.ramp, struct.unpack_from("<d", raw, 0x18)[0]),
                "damping": _scalar(state.damping, struct.unpack_from("<d", raw, 0x28)[0]),
                "plane_offset": _scalar(state.plane_offset, struct.unpack_from("<d", raw, 0x88)[0]),
                "pressure_pa": _scalar(settings1["gas"]["pressure_pa"],
                                       struct.unpack_from("<d", raw, 0x48)[0]),
                "temperature_k": _scalar(settings1["carcass_temperature_k"],
                                          struct.unpack_from("<d", raw, 0x60)[0]),
                "selected_force": [_scalar(a, b) for a, b in zip(
                    prepared.assembly_inputs["selected_force"], struct.unpack_from("<3d", raw, 0xC8))],
                "selected_torque": [_scalar(a, b) for a, b in zip(
                    prepared.assembly_inputs["selected_torque"], struct.unpack_from("<3d", raw, 0xE0))]}
    return {"identity": {"native_before_sha256": before_sha,
                         "native_manifest_sha256": manifest_sha,
                         "source_before_sha256": BEFORE_SHA,
                         "tgm_sha256": PROBE_SHA},
            "native_case0_completed_steps": observed["case0_success"]["completed_steps"],
            "native_pre_step_force_calls": observed["case1_entry"]["force_call_count"],
            "fields": fields, "controls": controls,
            "scope": "Source Case-1 initializer conditionally seeded with ramp/damping measured at native Case-0 return. This tests fresh Case-1 construction only; it is not independent Case-0 replay or Case-1 integration parity."}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("native_entry", type=Path)
    parser.add_argument("tgm", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Fresh output required")
    result = compare(args.native_entry, args.tgm)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"fields": {k: (v["exact"], v["components"])
                                 for k, v in result["fields"].items()},
                      "controls_exact": all(v["exact"] if isinstance(v, dict) else
                                            all(item["exact"] for item in v)
                                            for v in result["controls"].values())}))


if __name__ == "__main__":
    main()
