"""Verify C structural scheduling against the existing native-solver loop."""

import argparse
import json
from pathlib import Path
import struct
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from derive_sport_case0_idle_controls import build as source_controls, SCENARIO, TGM
from predict_sport_case0_first4 import prepare_case0_entry
from run_sport_case0_source_idle100 import CALIBRATION
from tyres.reconstruction.native_axisymmetric import NativeAxisymmetric
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_structural_schedule import NativeStructuralSchedule
from tyres.reconstruction.qsa_automated import AdaptiveHistory, prepare_structural_test, structural_settings
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend, _array, _vectors
from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary, ResidentPatch
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.tyre_build_backend import NATIVE


def bits_state(state, contact):
    return tuple(bytes(_vectors(getattr(state, name))) for name in ("positions", "velocities", "forces")) + (
        bytes(_array(contact)),
        bytes(_array(x for group in state.bulk_groups for cell in group for record in cell.tetra_records
                     for x in record.rotation)),
        struct.pack("<Iddd2dd", state.step_counter, state.ramp, state.damping, state.plane_offset,
                    *state.patch_force, state.width_parameter),
    )


def axis_loop(solver, history, settings, mass, budget, display_counter, before):
    steps = (solver._state.counter + 1) & 0xffffffff
    limit = steps + budget
    count = expanded = 0
    original_terminal = None
    started = perf_counter()
    while steps < limit:
        chunk = min(limit - steps, 1000 - steps % 1000)
        history, metric = solver.advance(history, chunk, step_factor=settings["step_factor"],
                                         time_scale=settings["time_scale_s"], total_mass=mass)
        steps += chunk
        if solver.completion_checked:
            count += 1
            if metric.complete and before:
                # Match the existing observer: sample before expansion, then
                # resume the ordinary display call on the same boundary.
                original_terminal = struct.pack(f"<{3 * solver.count}d", *solver._state.positions[:3 * solver.count])
            display_counter, changed = solver.apply_display(display_counter)
            expanded += int(changed)
            if metric.complete:
                break
            solver.refresh()
            solver.refresh()
    return (steps, count, display_counter, expanded, history, metric,
            original_terminal), perf_counter() - started


def verify_axis(schedule, entry, history, settings, mass, prepared):
    state, contact = entry
    old = NativeAxisymmetric(schedule.path, prepared, state, contact)
    new = NativeAxisymmetric(schedule.path, prepared, state, contact)
    # Resume both paths in the middle of the first structural block.
    split = dict(step_factor=settings["step_factor"], time_scale=settings["time_scale_s"], total_mass=mass)
    old_history, _ = old.advance(history, 137, **split)
    new_history, _ = new.advance(history, 137, **split)
    assert old_history == new_history
    expected, loop_s = axis_loop(old, old_history, settings, mass, 3500, 0xffffffff, False)
    start = perf_counter()
    actual = schedule.axis(new, new_history, **split, max_steps=3500, display_counter=0xffffffff)
    scheduled_s = perf_counter() - start
    assert expected[:6] == (actual.steps, actual.boundaries, actual.display_counter, actual.display_expansions,
                            actual.history, actual.metric)
    assert actual.steps == 3637 and actual.boundaries == 3 and actual.display_counter == 2
    assert not actual.terminal_display_pending
    assert bits_state(*old.get_state()) == bits_state(*new.get_state())

    # Use the actual Sport225 fixed-control initial state. Raise the
    # completion threshold only to exercise an early terminal display.
    old = NativeAxisymmetric(schedule.path, prepared, state, contact)
    new = NativeAxisymmetric(schedule.path, prepared, state, contact)
    threshold_fixture_mass = 1e10
    expected, _ = axis_loop(old, history, settings, threshold_fixture_mass, 1019, 7, True)
    actual = schedule.axis(new, history, **dict(split, total_mass=threshold_fixture_mass),
                           max_steps=1019, display_counter=7)
    assert actual.steps == 1000 and actual.terminal_display_pending and actual.display_counter == 8
    assert actual.stopped == "converged_block"
    observed = struct.pack(f"<{3 * new.count}d", *new._state.positions[:3 * new.count])
    assert expected[6] == observed
    assert schedule.finish_display(new, actual)
    assert bits_state(*old.get_state()) == bits_state(*new.get_state())
    assert observed != struct.pack(f"<{3 * new.count}d", *new._state.positions[:3 * new.count])
    try:
        schedule.axis(new, actual.history, **split, max_steps=1, display_counter=actual.display_counter)
    except ValueError:
        pass
    else:
        raise AssertionError("A completed structural test accepted more scheduled steps")

    new = NativeAxisymmetric(schedule.path, prepared, state, contact)
    limited = schedule.axis(new, history, **split, max_steps=2010, display_counter=0, max_seconds=1e-12)
    assert limited.stopped == "wall_time_limit" and limited.steps == 1000
    old = NativeAxisymmetric(schedule.path, prepared, state, contact)
    new = NativeAxisymmetric(schedule.path, prepared, state, contact)
    expected, _ = axis_loop(old, history, settings, mass, 50000, 0, True)
    actual = schedule.axis(new, history, **split, max_steps=50000, display_counter=0)
    assert actual.stopped == "converged_block"
    assert expected[6] == struct.pack(f"<{3 * new.count}d", *new._state.positions[:3 * new.count])
    schedule.finish_display(new, actual)
    assert expected[:3] == (actual.steps, actual.boundaries, actual.display_counter)
    assert expected[4:6] == (actual.history, actual.metric)
    assert bits_state(*old.get_state()) == bits_state(*new.get_state())
    return dict(crossed_boundaries=3, compared_steps=3500, scheduled_s=scheduled_s, reference_loop_s=loop_s,
                uint32_display_counter_wrap_exact=True, terminal_observation_before_display_exact=True,
                single_boundary_deadline=True, actual_case0_converged_steps=actual.steps)


def verify_workspace(schedule, model, base, mass, history):
    settings, _ = structural_settings(base, test_index=3, total_mass=mass,
        gauge_pressure=234100., temperature=353.15, rotation_squared=0.)
    prepared = prepare_structural_test(model, settings, axisymmetric=False)
    workspace_library = PatchWorkspaceLibrary(schedule.path)
    def fast():
        inputs = {**prepared.assembly_inputs, "bulk_batch_kernel": NativeBulkBatch(NATIVE / "rf2_bulk_batch.dll")}
        return FastQsaBackend(NATIVE / "rf2_qsa_fast.dll", state=prepared.state, assembly_inputs=inputs)
    options = dict(state=prepared.state, contact=prepared.plane_magnitudes, history=history,
                   steps=0, gas=prepared.gas, step_factor=settings["step_factor"], time_scale_s=settings["time_scale_s"],
                   goal_load_n=settings["goal_load_n"])
    results = []
    for getter_count in (0, 2):
        with (ResidentPatch(workspace_library, **options, fast=fast(), getters_per_block=getter_count) as old,
              ResidentPatch(workspace_library, **options, fast=fast(), getters_per_block=getter_count) as new):
            old.advance(31)
            new.advance(31)
            started = perf_counter()
            chunks = (69, 100, 100, 37)
            for count in chunks:
                block = old.advance(count)
            loop_s = perf_counter() - started
            started = perf_counter()
            run = schedule.workspace(new, max_steps=sum(chunks))
            scheduled_s = perf_counter() - started
            assert run.steps == 337 and run.last_metric == block.completion is None
            assert run.boundaries == 3 and run.getter_calls == getter_count * 3
            assert run.rotation_refreshes == old.refreshes - 1
            got_old = old.materialize()
            got_new = new.materialize()
            assert got_old == got_new
            assert bits_state(got_old.state, got_old.contact) == bits_state(got_new.state, got_new.contact)
            results.append(dict(getters=run.getter_calls, steps=run.steps, reference_loop_s=loop_s,
                                scheduled_s=scheduled_s, most_recent_boundary_metric_exact=True))
    return results


def verify(library):
    schedule = NativeStructuralSchedule(library)
    seed = source_controls(TGM, SCENARIO, CALIBRATION)
    settings, mass = seed["case0_controls"], seed["source_total_mass_kg"]
    history = AdaptiveHistory(**seed["initial_adaptive_history"])
    model = load_tgm(TGM).require_valid()
    prepared = prepare_structural_test(model, settings, axisymmetric=True)
    entry = prepare_case0_entry(prepared)
    return dict(axisymmetric=verify_axis(schedule, entry, history, settings, mass, prepared),
                workspace=verify_workspace(schedule, model, settings, mass, history),
                library_sha256=schedule.sha256, exact=True,
                scope="Existing C numerical blocks under Python control versus the native per-test controller. "
                      "Terminal threshold fixture checks the display barrier. This is not a tTool comparison.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dll", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = verify(args.dll)
    if args.out:
        with args.out.open("x", encoding="utf-8") as file:
            json.dump(result, file, indent=2)
            file.write("\n")
    print(json.dumps(result, indent=2))
