"""Verify the display phase and two force getters against real native grid results."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from time import monotonic

from compare_calculated_grid_native import _compare
from compare_qsa_grid_structure import read_native_prefix
from tyre_build_grid import CASE_LIMIT, source_grid
from tyre_build_backend import NATIVE, bind_backend, prepare_case0_entry, source_calibration, source_controls
from tyres.reconstruction.native_axisymmetric import NativeAxisymmetric
from tyres.reconstruction.native_bulk import NativeHexForce
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_compliance import RingObservation, compliance_from_tests, initial_compliance, invert_compliance
from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary, ResidentPatch
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline


def _axisymmetric(pipeline, library, case):
    settings = pipeline.current_settings
    solver = NativeAxisymmetric(library, pipeline.prepared, pipeline.state, pipeline.contact)
    steps = 0
    while steps < CASE_LIMIT:
        pipeline.history, metric = solver.advance(pipeline.history, 1000,
            step_factor=settings["step_factor"], time_scale=settings["time_scale_s"],
            total_mass=pipeline.total_mass)
        steps += 1000
        if metric.complete:
            pipeline.state, pipeline.contact = solver.get_state()
            pipeline.last_completion = metric
            observed = pipeline.observe(case)
            pipeline.display_counter, _ = solver.apply_display(pipeline.display_counter)
            pipeline.state, pipeline.contact = solver.get_state()
            return steps, observed
        pipeline.display_counter, _ = solver.apply_display(pipeline.display_counter)
        solver.refresh()
        solver.refresh()
    raise ValueError(f"Case {case} did not converge within {CASE_LIMIT} steps")


def _full(pipeline, workspace, bulk, case):
    settings = pipeline.current_settings
    _, fast = bind_backend(pipeline, bulk)
    with ResidentPatch(workspace, fast=fast, state=pipeline.state, contact=pipeline.contact,
            history=pipeline.history, steps=0, gas=pipeline.prepared.gas,
            step_factor=settings["step_factor"], time_scale_s=settings["time_scale_s"],
            goal_load_n=settings["goal_load_n"], getters_per_block=2) as solver:
        while solver.steps < CASE_LIMIT:
            block = solver.advance(100)
            if block.completion and block.completion.complete:
                break
        result = solver.materialize()
    if result.stopped != "converged_block":
        raise ValueError(f"Case {case} did not converge within {CASE_LIMIT} steps")
    pipeline.state, pipeline.contact, pipeline.history = result.state, result.contact, result.history
    pipeline.last_completion = result.completion
    return result.steps, pipeline.observe(case)


def verify(tgm, library, native_snapshot, points, out):
    started = monotonic()
    model, conditions = source_grid(tgm)
    native, bound, _, _ = read_native_prefix(native_snapshot, model, len(conditions))
    if not 1 <= points <= min(len(conditions), bound // 5):
        raise ValueError("The chosen source points require completed native observations")
    base, mass = source_controls(model)
    calibration = source_calibration(model, base)
    base["time_scale_s"] = calibration["timeScaleSeconds"]
    workspace = PatchWorkspaceLibrary(library)
    bulk = NativeBulkBatch(NATIVE / "rf2_bulk_batch.dll")
    pipeline = StructuralPipeline(model, base, total_mass=mass, condition=conditions[0],
        adaptive_history=AdaptiveHistory(0, 0., 0., 0., 0), display_counter=0,
        rounding_policy="nearest_even", bulk_force_kernel=NativeHexForce(NATIVE / "rf2_bulk.dll"))
    rows = []
    for point in range(points):
        pipeline.condition = conditions[point]
        cases = []
        for case in range(5):
            pipeline.case_index = case
            pipeline.advance()
            if point == 0 and case == 0:
                pipeline.state, pipeline.contact = prepare_case0_entry(pipeline.prepared)
            entry = dict(displayCounter=pipeline.display_counter, adaptiveHistory=asdict(pipeline.history),
                         ramp=pipeline.state.ramp, damping=pipeline.state.damping)
            if pipeline.symmetric:
                steps, observed = _axisymmetric(pipeline, library, case)
            else:
                steps, observed = _full(pipeline, workspace, bulk, case)
            cases.append(dict(steps=steps, entry=entry, observation=observed))
            pipeline.initialized = False
        baseline = cases[0]["observation"]
        observations = [RingObservation(tuple(row["observation"]["ring"]["center"]),
                        tuple(row["observation"]["ring"]["rotation"])) for row in cases]
        matrix = compliance_from_tests(initial_compliance(), mass, *observations)["matrix"]
        packed = invert_compliance(matrix)["header12_23"]
        reference = native[point]
        parts = dict(baseline=_compare(baseline["header0_11"][:9], reference[:9], "d"),
                     inverse=_compare(packed, reference[12:24], "d"),
                     profile=_compare(baseline["lookup_profile_f64"], reference[24:], "d"))
        rows.append(dict(point=point, condition=conditions[point], cases=cases, comparison=parts))
        current = dict(engine="resident_C_controller_getter_verification", sourceSha256=model.sha256,
                       nativeSolvedInputUsed=False, gettersAfterNonterminalBlock=2,
                       completed=point+1, target=points, elapsedSeconds=monotonic()-started,
                       calibration=calibration, rows=rows)
        temporary = out.with_suffix(".tmp")
        temporary.write_text(json.dumps(current, indent=2, allow_nan=False)+"\n", encoding="utf-8")
        temporary.replace(out)
    return current


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tgm", "native-snapshot", "library", "out"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--points", type=int, default=1)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a fresh report path")
    result = verify(args.tgm, args.library, args.native_snapshot, args.points, args.out)
    print(json.dumps({key:result[key] for key in ("completed","target","elapsedSeconds")}))
