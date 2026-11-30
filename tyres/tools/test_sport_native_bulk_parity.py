"""Bounded full-step Sport225 parity of hash-bound DLL and Python hex force."""
from __future__ import annotations

import argparse
from dataclasses import fields, is_dataclass, replace
import json
from pathlib import Path
import struct
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]
from capture_rf2_qsa_matrix import digest
from compare_sport_case5_start_to512 import _start, _target
from compare_sport_patch_first_force import _vectors
from compare_sport_step512_to538 import _controls
from tyres.reconstruction.native_bulk import NativeHexForce
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.qsa_step import nonaxisymmetric_step
from tyres.reconstruction.tgm_input import load_tgm

TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"
START = ROOT / "tyres/output/reconstruction/sport225-patch-step-20261130-41896"
STEP512 = ROOT / "tyres/output/reconstruction/sport225-step512-rotation-20261130-30684"
DLL = ROOT / "tyres/output/reconstruction/native/rf2_bulk.dll"
COUNT = 11956


def first_difference(a, b, path="result"):
    if type(a) is not type(b):
        return {"path": path, "python_type": type(a).__name__, "dll_type": type(b).__name__}
    if is_dataclass(a):
        for field in fields(a):
            diff = first_difference(getattr(a, field.name), getattr(b, field.name),
                                    f"{path}.{field.name}")
            if diff is not None:
                return diff
        return None
    if isinstance(a, (tuple, list)):
        if len(a) != len(b):
            return {"path": path, "python_len": len(a), "dll_len": len(b)}
        for i, (x, y) in enumerate(zip(a, b)):
            diff = first_difference(x, y, f"{path}[{i}]")
            if diff is not None:
                return diff
        return None
    if isinstance(a, dict):
        if a.keys() != b.keys():
            return {"path": path, "python_keys": list(a), "dll_keys": list(b)}
        for k in a:
            diff = first_difference(a[k], b[k], f"{path}[{k!r}]")
            if diff is not None:
                return diff
        return None
    equal = struct.pack("<d", a) == struct.pack("<d", b) if isinstance(a, float) else a == b
    if not equal:
        return {"path": path, "python": a, "dll": b}
    return None


def run(*, limit_seconds: float = 120.) -> dict:
    started = monotonic()
    start_before, start_manifest, phases = _start(START)
    target_before, target_manifest, target_header, target_states = _target(STEP512)
    if (start_before["pid"] == target_before["pid"] or
            start_manifest["source_sha256"] != target_manifest["source_sha256"] or
            start_manifest["tgm_sha256"] != target_manifest["tgm_sha256"] or
            digest(TGM.read_bytes()) != start_manifest["tgm_sha256"]):
        raise ValueError("Sport225 source/capture provenance")
    native = NativeHexForce(DLL)
    model = load_tgm(TGM).require_valid()
    cases = []
    for name, header in (("case5_start_counter0", phases["step_entry"]["qsa_header"]),
                         ("native_seed_counter512", target_header)):
        if monotonic() - started > limit_seconds:
            raise TimeoutError("Sport225 parity wall-time gate before next case")
        controls = _controls(header, start_before if name.startswith("case5") else target_before)
        controls["step_counter"] = 0xffffffff if name.startswith("case5") else 511
        prepared = prepare_source_state(model, controls)
        if name.startswith("case5"):
            state = replace(prepared.state, forces=((0., 0., 0.),)*COUNT)
        else:
            state = replace(prepared.state, positions=_vectors(target_states, 0x30),
                            velocities=_vectors(target_states, 0x18),
                            forces=_vectors(target_states, 0x98))
        kw = {"gas": prepared.gas, "step_factor": controls["step_factor"],
              "time_scale": controls["time_scale_s"], "auto_damping": True,
              "goal_load": controls["goal_load_n"], "capture_stages": False}
        t = monotonic()
        python = nonaxisymmetric_step(state, assembly_inputs=prepared.assembly_inputs, **kw)
        py_seconds = monotonic()-t
        if monotonic() - started > limit_seconds:
            raise TimeoutError("Sport225 parity wall-time gate before DLL case")
        t = monotonic()
        compiled = nonaxisymmetric_step(state, assembly_inputs={
            **prepared.assembly_inputs, "bulk_force_kernel": native}, **kw)
        dll_seconds = monotonic()-t
        difference = first_difference(python, compiled)
        cases.append({"case": name, "python_seconds": py_seconds, "dll_seconds": dll_seconds,
                      "full_step_bitwise_exact": difference is None,
                      "first_difference": difference,
                      "refresh_rotations": python.refresh_rotations,
                      "positions_exact": first_difference(python.state.positions,
                                                          compiled.state.positions) is None,
                      "velocities_exact": first_difference(python.state.velocities,
                                                           compiled.state.velocities) is None,
                      "forces_exact": first_difference(python.state.forces,
                                                       compiled.state.forces) is None})
        if difference is not None:
            break
    return {"dll_sha256": native.build_report["output_sha256"],
            "source_sha256": native.build_report["source_sha256"],
            "tgm_sha256": start_manifest["tgm_sha256"],
            "cross_run_seed": True, "elapsed_seconds": monotonic()-started,
            "cases": cases, "all_exact": len(cases) == 2 and all(c["full_step_bitwise_exact"] for c in cases)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--limit-seconds", type=float, default=120.)
    args = p.parse_args()
    if args.out.exists() or not 1 <= args.limit_seconds <= 7200:
        p.error("Fresh output and bounded time limit required")
    report = run(limit_seconds=args.limit_seconds)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
