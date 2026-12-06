"""Compare a bounded resident C block against the preexisting Sport225 solver."""

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
from statistics import median
import struct
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from derive_sport_case0_idle_controls import build as source_controls, SCENARIO, TGM
from predict_sport_case0_first4 import prepare_case0_entry
from run_sport_case0_source_idle100 import CALIBRATION
from tyres.reconstruction.native_axisymmetric import NativeAxisymmetric
from tyres.reconstruction.native_bulk import NativeHexForce
from tyres.reconstruction.qsa_automated import AdaptiveHistory, adaptive_update, prepare_structural_test
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.reconstruction.tgm_input import load_tgm


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def raw(rows):
    return b"".join(struct.pack("<3d", *item) for item in rows)


def benchmark(dll, bulk, steps, repeats):
    seed = source_controls(TGM, SCENARIO, CALIBRATION)
    controls = seed["case0_controls"]
    mass = seed["source_total_mass_kg"]
    original_history = AdaptiveHistory(**seed["initial_adaptive_history"])
    fixture = prepare_structural_test(load_tgm(TGM).require_valid(), controls, axisymmetric=True)
    entry, contact0 = prepare_case0_entry(fixture)
    sections = fixture.assembly_inputs["sections"]
    active = len(entry.positions) // sections
    native_kernel = NativeHexForce(bulk)
    inputs = {**fixture.assembly_inputs, "bulk_force_kernel": native_kernel,
              "bulk_topology": AxisymmetricBulkTopology.prepare(entry.bulk_groups, len(entry.positions))}
    step_factor = controls["step_factor"]
    time_scale = controls["time_scale_s"]

    def reference():
        state, contact, history = entry, contact0, original_history
        started = perf_counter()
        for _ in range(steps):
            result = axisymmetric_step(state, assembly_inputs=inputs, gas=fixture.gas,
                step_factor=step_factor, time_scale=time_scale, previous_plane_magnitudes=contact,
                auto_damping=True, capture_stages=False, _validated=True)
            state, contact = result.state, result.assembly.plane_magnitudes
            metric = completion_metric(state.forces[:active], total_mass=mass, full_state_count=len(entry.positions),
                                       section_count=sections, axisymmetric=True)
            adaptation = adaptive_update(history, mean_force=metric.mean_force_norm, ramp=state.ramp,
                                         user_dt_multiplier=step_factor, round_to_int=round)
            state, history = replace(state, ramp=adaptation.ramp), adaptation.history
        return (state, contact, history, metric), perf_counter() - started

    def accelerated():
        started = perf_counter()
        resident = NativeAxisymmetric(dll, fixture, entry, contact0)
        bind_s = perf_counter() - started
        started = perf_counter()
        history, metric = resident.advance(original_history, steps, step_factor=step_factor,
                                            time_scale=time_scale, total_mass=mass)
        integration_s = perf_counter() - started
        started = perf_counter()
        state, contact = resident.get_state()
        materialize_s = perf_counter() - started
        return (state, contact, history, metric), bind_s, integration_s, materialize_s

    rows = []
    for i in range(repeats):
        if i % 2:
            native, bind_s, integration_s, materialize_s = accelerated()
            python, reference_s = reference()
        else:
            python, reference_s = reference()
            native, bind_s, integration_s, materialize_s = accelerated()
        if (native != python or any(raw(getattr(native[0], attr)) != raw(getattr(python[0], attr))
                                     for attr in ("positions", "velocities", "forces"))):
            raise RuntimeError("Ordered C and Python trajectories differ")
        rows.append(dict(reference_s=reference_s, native_bind_s=bind_s, native_integration_s=integration_s,
                         native_materialize_s=materialize_s))
    return dict(schema_version=1, lookup_tgm_sha256=sha(TGM), case=0, steps=steps, repetitions=rows,
                medians_s={key: median(r[key] for r in rows) for key in rows[0]}, dll_sha256=sha(dll),
                bulk_dll_sha256=sha(bulk), exact=True,
                scope="Existing Python with native hex forces vs resident C. Same fresh Sport225 entry; "
                      "excludes shared source preparation. Not a complete tTool or QSA timing comparison.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--bulk-dll", type=Path, required=True)
    parser.add_argument("--steps", type=int, default=33)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.steps <= 1000 or not 1 <= args.repeats <= 5 or args.out.exists():
        parser.error("Require 1..1000 steps, 1..5 repeats and a new report path")
    report = benchmark(args.dll, args.bulk_dll, args.steps, args.repeats)
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(args.out)
