"""Verify fixed-control source preparation reuse against independent fresh preparations."""

import argparse
import json
from pathlib import Path
import struct
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from tyres.reconstruction.qsa_automated import prepare_structural_test, structural_settings
from tyres.reconstruction.qsa_structural_preparation_cache import StructuralPreparationCache
from tyres.tools.tyre_build_backend import source_controls
from tyres.reconstruction.tgm_input import load_tgm


TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"


def controls_bytes(prepared):
    p = prepared.state
    inputs = prepared.assembly_inputs
    return struct.pack("<13d", p.ramp, p.damping, p.plane_offset, *p.patch_force, p.width_parameter,
                       inputs["angular_speed"], *inputs["selected_force"], *inputs["selected_torque"])


def verify():
    model = load_tgm(TGM).require_valid()
    base, mass = source_controls(model)
    cache = StructuralPreparationCache()
    cases = [(case, 234100., 353.15, 0.) for case in range(5)]
    cases += [(0, 259100., 353.15, 10400.), (4, 259100., 353.15, 10400.), (0, 245000., 368.15, 0.)]
    cold_s = warm_s = 0.
    for index, (case, pressure, temperature, speed2) in enumerate(cases):
        inherited = {**base, "ramp": .25 + .04 * index, "damping": .991 + .0005 * (index % 3)}
        settings, symmetric = structural_settings(inherited, test_index=case, total_mass=mass,
            gauge_pressure=pressure, temperature=temperature, rotation_squared=speed2)
        started = perf_counter()
        old = prepare_structural_test(model, settings, axisymmetric=symmetric)
        cold_s += perf_counter() - started
        started = perf_counter()
        new = cache(model, settings, axisymmetric=symmetric)
        warm_s += perf_counter() - started
        assert old == new and controls_bytes(old) == controls_bytes(new)
        # A consumer can attach kernels or alter link copies without changing
        # any later fresh test's static source inputs.
        new.assembly_inputs["test_only"] = True
        new.assembly_inputs["link_coefficients"][0][0]["rest_length"] = 123.
        del old, new
    assert cache.hits == 5 and cache.misses == 3
    return dict(cases_compared=len(cases), cache_hits=cache.hits, cache_misses=cache.misses, exact=True,
                isolated_settings_and_link_copies=True, fresh_preparation_s=cold_s,
                cached_preparation_s=warm_s, speedup=cold_s/warm_s,
                scope="Sport225 fixed-control source preparation only; C integration and observation excluded.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = verify()
    if args.out:
        with args.out.open("x", encoding="utf-8") as file:
            json.dump(result, file, indent=2)
            file.write("\n")
    print(json.dumps(result, indent=2))
