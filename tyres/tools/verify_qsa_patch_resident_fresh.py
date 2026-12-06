"""Verify resident Patch blocks from a copied fresh Sport225 checkpoint."""

import argparse
from dataclasses import astuple, replace
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import struct
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.qsa_air_volume import air_volume
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend, _array, _vectors
from tyres.reconstruction.qsa_fast_patch_block_v7 import FastPatchBlockV7
from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary, ResidentPatch
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.qsa_volume import sum_contact_normal_force
from tyres.tools.patch_contact_checkpoint_v6 import load, save
from tyres.tools.tyre_build_patch_start import NATIVE, advance_prepared, completed_predecessor, prepare_declared


def fast_backend(prepared, state):
    inputs = {**prepared.assembly_inputs, "bulk_batch_kernel": NativeBulkBatch(NATIVE / "rf2_bulk_batch.dll")}
    return FastQsaBackend(NATIVE / "rf2_qsa_fast.dll", state=state, assembly_inputs=inputs)


def timing_case(library, prepared, settings, seed, chunks, *, workspace):
    state, contact, history, steps = seed
    arguments = dict(gas=prepared.gas, step_factor=settings["step_factor"],
                     time_scale_s=settings["time_scale_s"], goal_load_n=settings["goal_load_n"])
    started = perf_counter()
    fast = fast_backend(prepared, state)
    if workspace:
        backend = ResidentPatch(library, fast=fast, state=state, contact=contact, history=history,
                                steps=steps, **arguments)
    else:
        backend = FastPatchBlockV7(fast=fast, block_dll=NATIVE / "rf2_qsa_fast_block_v4.dll")
    ready = perf_counter()
    boundaries = []
    try:
        if workspace:
            for count in chunks:
                status = backend.advance(count)
                boundaries.append((status.steps, status.getters, status.completion))
                if status.completion and status.completion.complete:
                    break
            advanced = perf_counter()
            result = backend.materialize()
        else:
            latest = None
            getters = 0
            for count in chunks:
                result = backend.advance(state, contact, history, assembly_inputs=fast.inputs,
                                         steps_done=steps, step_limit=steps+count, **arguments)
                boundaries.append((result.steps, result.getter_calls, result.completion))
                state, contact, history, steps = result.state, result.contact, result.history, result.steps
                latest = latest if result.completion is None else result.completion
                getters += result.getter_calls
                if result.stopped == "converged_block":
                    break
            result = replace(result, completion=latest, getter_calls=getters)
            advanced = perf_counter()
    finally:
        if workspace:
            backend.close()
    finished = perf_counter()
    times = dict(bind_s=ready-started, advance_s=advanced-ready, extract_s=finished-advanced,
                 end_to_end_s=finished-started)
    payload = (bytes(_vectors(result.state.positions)), bytes(_vectors(result.state.velocities)),
               bytes(_vectors(result.state.forces)), bytes(_array(result.contact)), bytes(fast.packed.records))
    return result, boundaries, payload, times


def equal_trial(a, b, prepared):
    legacy, old_boundaries, old_payload, _ = a
    resident, new_boundaries, new_payload, _ = b
    assert old_payload == new_payload
    assert legacy == resident and old_boundaries == new_boundaries
    for (steps, getters, completion) in old_boundaries:
        assert getters in (0, 2)
        if completion is None:
            assert getters == 0
        else:
            assert not completion.axisymmetric and (getters == 0) == completion.complete
    # Explicit physics-facing summaries at the output boundary.
    inputs = prepared.assembly_inputs
    def measures(progress):
        load = sum_contact_normal_force(progress.contact)
        volume = air_volume(progress.state.positions, [row[0] for row in inputs["inner_geometry"]],
            section_count=inputs["sections"], layer_count=inputs["layers"],
            rim_volume=prepared.gas.rim_volume).volume
        return struct.pack("<dd", load, volume)
    assert measures(legacy) == measures(resident)


def fresh_seed_checkpoint(args):
    if args.patch_predecessor is None:
        model, profile, base, history, lineage, physics = completed_predecessor(args.structure, args.tgm)
        prepared, settings, _, state, proof = prepare_declared(model, profile, base, history)
        source = dict(tgm_sha256=model.sha256, origin="fresh_tgm_source",
                      structural_lineage=lineage, structural_physics=physics, case=0, test=0,
                      position_selection=proof)
    else:
        from tyres.tools.tyre_build_patch_warm import prepare_successor
        report = json.loads(args.patch_predecessor.read_text())
        copy = args.out / "predecessor-snapshot"
        copied_checkpoint = copy / "state.checkpoint"
        shutil.copytree(report["stateCheckpoint"], copied_checkpoint)
        report["stateCheckpoint"] = str(copied_checkpoint.resolve())
        report_copy = copy / "result.json"
        report_copy.write_text(json.dumps(report, allow_nan=False) + "\n")
        prepared, settings, _, state, history, source, _, _ = prepare_successor(
            structural_result=args.structure, tgm=args.tgm, previous_report=report_copy)
    seed = advance_prepared(prepared, settings, state, prepared.plane_magnitudes, history,
                            max_steps=137, max_seconds=120.)
    if seed.steps != 137 or seed.stopped != "step_limit":
        raise ValueError("Expected bounded fresh Patch seed")
    save(args.out / "seed.checkpoint", seed, provenance=source)
    return prepared, settings, source


def fixed_force_checks(args, library):
    model, profile, base, history, _, _ = completed_predecessor(args.structure, args.tgm)
    reports = []
    for case in range(7, 11):
        test = 0 if case in (7, 9) else 9
        prepared, settings, _ = prepare_fixed_force_patch_source_test(
            model, base, structural_records=[profile], case=case, test=test, normal=(0., 1., 0.))
        seed = (prepared.state, prepared.plane_magnitudes, history, 0)
        old = timing_case(library, prepared, settings, seed, (31, 69, 37), workspace=False)
        new = timing_case(library, prepared, settings, seed, (31, 69, 37), workspace=True)
        equal_trial(old, new, prepared)
        state = new[0].state
        reports.append(dict(case=case, test=test, steps=new[0].steps, signed_force=state.patch_force,
                            width=state.width_parameter, getters=new[0].getter_calls, all_exact=True))
    return reports


def verify(args):
    args.out.mkdir(parents=True, exist_ok=False)
    prepared, settings, source = fresh_seed_checkpoint(args)
    seed_path = args.out / "seed.checkpoint"
    seed = load(seed_path, prepared.state, expected_provenance=source)
    library = PatchWorkspaceLibrary(args.dll)
    # Start at step 137. The first 62 steps stop at 199, the next crosses
    # precisely one 100-step boundary, then the comparison stops mid-block.
    split = (31, 31, 1, 37, 100, 19)
    old = timing_case(library, prepared, settings, seed, split, workspace=False)
    new = timing_case(library, prepared, settings, seed, split, workspace=True)
    equal_trial(old, new, prepared)
    split_boundaries = new[1]
    latest = new[0]
    resident_path = args.out / "resident.checkpoint"
    resident_source = {**source, "workspace_binary_sha256": library.binary_sha256,
                       "workspace_manifest_sha256": library.manifest_sha256}
    save(resident_path, latest, provenance=resident_source)
    restored = load(resident_path, prepared.state, expected_provenance=resident_source)
    assert restored == (latest.state, latest.contact, latest.history, latest.steps)
    comparisons = {}
    for step_count in args.steps:
        rows = []
        for repetition in range(args.repeats):
            trials = {}
            for mode in ([True, False] if repetition % 2 else [False, True]):
                trials[mode] = timing_case(library, prepared, settings, seed,
                                           (100,) * (step_count // 100), workspace=mode)
            equal_trial(trials[False], trials[True], prepared)
            old, new = trials[False], trials[True]
            assert new[0].steps - seed[3] == step_count
            rows.append(dict(legacy=old[3], resident=new[3], getters=new[0].getter_calls,
                             speedup=old[3]["end_to_end_s"]/new[3]["end_to_end_s"]))
        comparisons[str(step_count)] = dict(
            resident_median_s=statistics.median(row["resident"]["end_to_end_s"] for row in rows),
            legacy_median_s=statistics.median(row["legacy"]["end_to_end_s"] for row in rows),
            median_paired_speedup=statistics.median(row["speedup"] for row in rows), trials=rows)
    force_fixtures = fixed_force_checks(args, library) if args.fixed_force_checks else []
    data = dict(all_exact=True, resident_checkpoint_roundtrip_exact=True,
        seed_steps=seed[3], seed_checkpoint=str(seed_path),
        seed_checkpoint_sha256=hashlib.sha256((seed_path / "manifest.json").read_bytes()).hexdigest(),
        structural_predecessor=source["structural_lineage"], case=source["case"], test=source["test"],
        dll_sha256=library.binary_sha256,
        split_boundaries=[dict(step=steps, getters=getters,
                               completion=astuple(metric) if metric is not None else None)
                          for steps, getters, metric in split_boundaries],
        comparisons=comparisons, fixed_force_fixtures=force_fixtures,
        scope="Fresh Sport225 singleton Patch test after an admitted source checkpoint. "
              "Identical legacy/resident input and chunks. Timings include mesh packing, native binding, "
              "step calls and Python materialization. Initial solve, library preflight, checkpoint disk I/O "
              "and byte comparisons are outside timed sections.")
    (args.out / "report.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    print(json.dumps({key: {k: v for k, v in value.items() if k != "trials"} for key, value in comparisons.items()}))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("tgm", "structure", "dll", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--steps", nargs="+", type=int, default=(100, 1000))
    parser.add_argument("--patch-predecessor", type=Path,
                        help="Use a copied converged Patch checkpoint to initialize the next test")
    parser.add_argument("--fixed-force-checks", action="store_true",
                        help="Also compare isolated Case7..10 fixed-force fixtures")
    arguments = parser.parse_args()
    if arguments.repeats < 1 or any(n < 100 or n > 1000 or n % 100 for n in arguments.steps):
        parser.error("Use positive repetitions and 100..1000 steps in 100-step increments")
    verify(arguments)
