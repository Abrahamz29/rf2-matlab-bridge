"""Resume source-only Patch tests from an admitted finite structural grid."""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, replace
import gzip
import json
import math
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.native_calculated_output import CalculatedTgmEncoder, Completed
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_multipoint import (
    AXES, PLANE_NORMAL, CompletedPatchCase, MultipointQsaGrid, point_from_completed_tests,
)
from tyres.reconstruction.qsa_native_crt_atan import load_atan_table
from tyres.reconstruction.qsa_native_crt_atan_small import atan2_observed
from tyres.reconstruction.qsa_patch_case_producer import SolvedPatchTest
from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary, advance_prepared_resident
from tyres.reconstruction.qsa_patch_source_setup import prepare_patch_source_test
from tyres.reconstruction.qsa_patch_source_setup_v2 import prepare_fixed_force_patch_source_test
from tyres.reconstruction.qsa_patch_warm_start_v1 import PatchPositionCache, select_patch_start_positions
from tyres.tools import tyre_build_grid
from tyres.tools.patch_contact_checkpoint_v6 import load, save
from tyres.tools.tyre_build_backend import NATIVE, build_provenance, sha, source_controls, vectors_sha
from tyres.tools.tyre_build_checkpoint import settings_digest
from tyres.tools.tyre_build_cli import write_report
from tyres.tools.tyre_build_patch_observation import PE, PE_SHA, observe


TOTAL = 110
STEPS_PER_TEST = 60000
KIND = "qsa_grid_patch"


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _dynamic(path):
    with gzip.open(path, "rt", encoding="utf-8") as file:
        return json.load(file)


@dataclass(frozen=True)
class GridSource:
    grid: MultipointQsaGrid
    workspace: PatchWorkspaceLibrary
    base: dict
    history: AdaptiveHistory
    identity: dict


def admit_structure(structural_result, library):
    result_path = Path(structural_result).resolve(strict=True)
    report = _read(result_path)
    if (report.get("kind") != "qsa_grid_structure" or report.get("status") != "grid_structure_complete"
            or report.get("nativeSolvedInputUsed") is not False):
        raise ValueError("A completed source-only structural grid is required before Patch")
    workspace = PatchWorkspaceLibrary(library)
    model, conditions = tyre_build_grid.source_grid(report["sourceTgm"])
    provenance = report["provenance"]
    expected = dict(schemaVersion=1, sourceSha256=model.sha256, sourceOnly=True,
        nativeLibrarySha256=workspace.binary_sha256, gridBackendSha256=sha(tyre_build_grid.__file__),
        residentAdapterSha256=sha(ROOT / "tyres/reconstruction/qsa_patch_resident.py"),
        provenance=build_provenance("native", workspace.path))
    count = 5 * len(conditions)
    if (provenance != expected or report["sourceSha256"] != model.sha256
            or report["pointCount"] != len(conditions) or report["currentTestIndex"] != count
            or report["conditions"] != list(conditions)
            or report["gridAxes"] != {axis: list(model.axes[axis]) for axis in AXES}):
        raise ValueError("Structural grid result, axes or solver identity differ")
    folder = Path(report["checkpointDirectory"]).resolve(strict=True)
    base, mass = source_controls(model)
    controls, manifest_sha = tyre_build_grid._read_resume(folder, identity=expected, base=base, total_cases=count)
    entries = controls["gridTests"]
    if (controls["initialized"] or len(entries) != count or report["completedTests"] != entries
            or report["calibration"] != controls["calibration"] or report["structuralSteps"] != controls["structuralSteps"]
            or report["currentTestSteps"] != controls["currentTestSteps"]
            or report["displayCounter"] != controls["displayCounter"]):
        raise ValueError("Structural report and terminal grid checkpoint differ")
    final = _dynamic(folder / "state.json.gz")
    if (final.get("schema_version") != 1 or final.get("kind") != "dynamic_qsa_checkpoint"
            or final.get("observation_mode") != "tyre_build_fresh_structure"
            or final.get("source_sha256") != model.sha256 or final.get("settings_sha256") != controls["settingsSha256"]
            or final.get("iteration") != controls["structuralSteps"]
            or any(not math.isfinite(final[key]) or not 0. <= final[key] <= 1. for key in ("ramp", "damping"))):
        raise ValueError("Invalid terminal structural-grid checkpoint state")
    digest = dict(**{key: vectors_sha(final[key]) for key in ("positions", "velocities", "forces")},
                  ramp=final["ramp"], damping=final["damping"], adaptiveHistory=controls["adaptiveHistory"])
    if report["stateDigest"] != digest:
        raise ValueError("Structural state digest differs from its report")
    metric = completion_metric(final["forces"], total_mass=mass, full_state_count=len(final["positions"]))
    if not metric.complete or report["latestCompletion"] != asdict(metric):
        raise ValueError("Structural terminal state does not reproduce the converged final metric")
    points = []
    for i, condition in enumerate(conditions):
        rows = entries[5 * i:5 * i + 5]
        points.append(point_from_completed_tests(
            tuple(condition[key] for key in tyre_build_grid.CONDITION_KEYS),
            rows, tuple(row["steps"] for row in rows)))
    grid = MultipointQsaGrid(model, points)
    if sha(PE) != PE_SHA:
        raise ValueError("The verified atan table executable is required for Patch observations")
    files = ("tyres/tools/tyre_build_grid_patch.py", "tyres/tools/tyre_build_patch_observation.py",
             "tyres/tools/patch_contact_checkpoint_v6.py", "tyres/reconstruction/qsa_multipoint.py",
             "tyres/reconstruction/qsa_patch_warm_start_v1.py", "tyres/reconstruction/qsa_patch_test_record.py",
             "tyres/reconstruction/qsa_patch_source_setup.py", "tyres/reconstruction/qsa_patch_source_setup_v2.py",
             "tyres/reconstruction/qsa_patch_force_defaults_v2.py")
    identity = dict(schema=1, tgm_sha256=model.sha256, structuralResultSha256=sha(result_path),
        structuralManifestSha256=manifest_sha, nativeLibrarySha256=workspace.binary_sha256,
        nativeManifestSha256=workspace.manifest_sha256, crtSha256=PE_SHA, structuralTests=count,
        sources={path: sha(ROOT / path) for path in files})
    base.update(time_scale_s=controls["calibration"]["timeScaleSeconds"], ramp=final["ramp"], damping=final["damping"])
    return GridSource(grid, workspace, base, AdaptiveHistory(**controls["adaptiveHistory"]), identity)


def _read_test(path, source, *, terminal):
    path = Path(path).resolve(strict=True)
    report = _read(path)
    provenance = report["provenance"]
    ordinal = report["ordinal"]
    if (report.get("kind") != KIND or provenance["grid"] != source.identity
            or provenance["tgm_sha256"] != source.grid.model.sha256
            or report.get("sourceOnly") is not True or report.get("nativeSolvedInputUsed") is not False
            or type(ordinal) is not int or not 0 <= ordinal < TOTAL or provenance["ordinal"] != ordinal
            or (report["case"], report["test"]) != divmod(ordinal, 10)
            or report["complete"] is not terminal
            or (report["stopped"] == "converged_block") != terminal):
        raise ValueError("Patch report lineage, order or status differs")
    folder = Path(report["stateCheckpoint"]).resolve(strict=True)
    manifest_path = folder / "manifest.json"
    manifest = _read(manifest_path)
    manifest_sha = sha(manifest_path)
    if (report["checkpointManifestSha256"] != manifest_sha
            or manifest["schema"] != 1 or manifest["provenance"] != provenance
            or manifest["state_sha256"] != sha(folder / "state.json.gz")
            or manifest["control_sha256"] != sha(folder / "control.json")):
        raise ValueError("Patch checkpoint files or provenance differ")
    controls = _read(folder / "control.json")
    steps = controls["steps"]
    if (type(steps) is not int or not 0 < steps <= STEPS_PER_TEST
            or steps != report["patchSteps"] or controls["adaptive_history"] != report["adaptiveHistory"]
            or (terminal and (steps % 100 or not report["completion"]["complete"]))):
        raise ValueError("Patch readiness or step history differs")
    return path, report, folder, controls


def _terminal_positions(row, source):
    _, report, folder, controls = row
    state = _dynamic(folder / "state.json.gz")
    if (state["source_sha256"] != source.grid.model.sha256 or state["observation_mode"] != "patch_contact"
            or state["settings_sha256"] != settings_digest(report["provenance"])
            or state["iteration"] != report["patchSteps"] or state["step_counter"] != report["patchSteps"] - 1
            or tuple(state["masses"]) != tuple(source.grid.reference["masses"])
            or len(state["positions"]) != len(source.grid.reference["positions"])
            or len(controls["contact"]) != len(state["positions"])
            or any(not math.isfinite(state[key]) or not 0. <= state[key] <= 1. for key in ("ramp", "damping"))):
        raise ValueError("Invalid Patch terminal state")
    metric = completion_metric(state["forces"], total_mass=source.grid.total_mass,
                               full_state_count=len(state["positions"]))
    if not metric.complete or report["completion"] != asdict(metric):
        raise ValueError("Patch terminal residual does not reproduce the reported completion")
    return state


def _link(path, report):
    return dict(report=str(path), reportSha256=sha(path), manifestSha256=report["checkpointManifestSha256"])


def _linked_terminal(link, source):
    if not isinstance(link, dict) or set(link) != {"report", "reportSha256", "manifestSha256"}:
        raise ValueError("A consecutive Patch predecessor link is required")
    row = _read_test(link["report"], source, terminal=True)
    if _link(*row[:2]) != link:
        raise ValueError("Patch predecessor report or manifest digest changed")
    return row


def _prepare_contact(source, previous):
    ordinal = previous[1]["ordinal"] + 1 if previous is not None else 0
    if ordinal >= TOTAL:
        raise ValueError("The final Patch test has no successor")
    case, test = divmod(ordinal, 10)
    base, history, latest = source.base, source.history, None
    if previous is not None:
        latest = _terminal_positions(previous, source)
        history = AdaptiveHistory(**previous[3]["adaptive_history"])
        base = {**base, "ramp": latest["ramp"], "damping": latest["damping"]}
    grid = source.grid
    prepare = prepare_fixed_force_patch_source_test if case >= 7 else prepare_patch_source_test
    prepared, settings, sweep = prepare(grid.model, base, structural_records=grid.profiles,
                                        case=case, test=test, normal=PLANE_NORMAL)
    structural_count = source.identity["structuralTests"]
    cache = None
    if test:
        earlier = None
        if test >= 2:
            row = _linked_terminal(previous[1]["provenance"]["previous"], source)
            if row[1]["ordinal"] != ordinal - 2:
                raise ValueError("Warm position cache is not consecutive")
            earlier = _terminal_positions(row, source)
        cache = PatchPositionCache(structural_count + ordinal - 1, tuple(map(tuple, latest["positions"])),
            structural_count + ordinal - 2 if earlier is not None else None,
            tuple(map(tuple, earlier["positions"])) if earlier is not None else None)
    selected = select_patch_start_positions(case=case, test=test, structural_test_count=structural_count,
        fresh_positions=prepared.state.positions, cache=cache)
    provenance = dict(grid=source.identity, tgm_sha256=grid.model.sha256, ordinal=ordinal,
        previous=_link(*previous[:2]) if previous is not None else None, settingsSha256=settings_digest(settings),
        selectedPositionsSha256=selected.proof["selected_sha256"], positionBranch=selected.branch,
        initializedAdaptiveCounter=history.counter)
    return prepared, settings, sweep, replace(prepared.state, positions=selected.positions), history, provenance, selected.proof


def run_grid_patch(*, structural_result, out, library, previous_report=None, resume=None,
                   max_steps=10000, max_seconds=120.):
    """Run one native-order test and save its V6 checkpoint and result report.

    Resume accepts the incomplete result report or its checkpoint directory.
    The per-call limits follow the resident solver: 1..60000 steps and
    1..7200 seconds.
    """
    started = monotonic()
    source = admit_structure(structural_result, library)
    retained = None
    if resume is not None:
        resume_path = Path(resume).resolve(strict=True)
        resume_is_checkpoint = resume_path.is_dir()
        report_path = resume_path.parent / "result.json" if resume_is_checkpoint else resume_path
        retained = _read_test(report_path, source, terminal=False)
        if resume_is_checkpoint and retained[2] != resume_path:
            raise ValueError("Partial Patch report points to a different checkpoint")
    if retained is not None:
        previous = retained[1]["provenance"]["previous"]
        if previous_report is not None and (previous is None or
                Path(previous_report).resolve(strict=True) != Path(previous["report"])):
            raise ValueError("Explicit predecessor differs from the partial Patch report")
        previous = _linked_terminal(previous, source) if previous is not None else None
    else:
        previous = _read_test(previous_report, source, terminal=True) if previous_report is not None else None
    prepared, settings, sweep, state, history, provenance, position_proof = _prepare_contact(source, previous)
    ordinal = provenance["ordinal"]
    case, test = divmod(ordinal, 10)
    contact, steps, previous_getters = prepared.plane_magnitudes, 0, 0
    if retained is not None:
        state, contact, history, steps = load(retained[2], prepared.state, expected_provenance=provenance)
        if steps >= STEPS_PER_TEST:
            raise ValueError("The unconverged Patch test reached its step limit")
        previous_getters = retained[1]["totalGetterCalls"]
    inputs = {**prepared.assembly_inputs, "bulk_batch_kernel": NativeBulkBatch(NATIVE / "rf2_bulk_batch.dll")}
    fast = FastQsaBackend(NATIVE / "rf2_qsa_fast.dll", state=state, assembly_inputs=inputs)
    progress = advance_prepared_resident(source.workspace, fast=fast, state=state,
        contact=contact, history=history, steps=steps, gas=prepared.gas,
        step_factor=settings["step_factor"], time_scale_s=settings["time_scale_s"],
        goal_load_n=settings["goal_load_n"], max_steps=max_steps, max_seconds=max_seconds)
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    folder = out / "state.checkpoint"
    save(folder, progress, provenance=provenance)
    complete = progress.stopped == "converged_block"
    report = dict(kind=KIND, schemaVersion=1, sourceOnly=True, nativeSolvedInputUsed=False,
        ordinal=ordinal, case=case, test=test, complete=complete, stopped=progress.stopped,
        status="patch_test_complete" if complete else (
            "patch_test_unconverged" if progress.steps == STEPS_PER_TEST else "bounded_partial"),
        patchSteps=progress.steps, invocationSteps=progress.steps - steps,
        completion=asdict(progress.completion) if progress.completion is not None else None,
        adaptiveHistory=asdict(progress.history), getterCalls=progress.getter_calls,
        totalGetterCalls=previous_getters + progress.getter_calls, stateCheckpoint=str(folder),
        checkpointManifestSha256=sha(folder / "manifest.json"), provenance=provenance,
        resumedFromManifestSha256=retained[1]["checkpointManifestSha256"] if retained is not None else None,
        positionSelection=position_proof, planeOffsetM=settings["plane_offset"],
        nominalDeflectionStepM=sweep["nominal_deflection_step_m"], runtimeReady=False)
    if complete:
        angles = load_atan_table(PE)
        actual = progress.state
        record, completion = observe(source.grid.model, prepared, settings, sweep,
            dict(positions=actual.positions, masses=actual.masses, patch_force=actual.patch_force,
                 plane_offset=actual.plane_offset, target_x=settings["target_x"], target_z=settings["target_z"]),
            dict(contact=progress.contact), report, atan2_fn=lambda y, x: atan2_observed(y, x, angles))
        observed = out / "observation.json"
        write_report(observed, dict(ordinal=ordinal, checkpointManifestSha256=report["checkpointManifestSha256"],
                                   record=asdict(record), completion=asdict(completion)))
        report["observationSha256"] = sha(observed)
    report["elapsedSeconds"] = monotonic() - started
    write_report(out / "result.json", report)
    return report


def export_grid_patch(*, structural_result, latest, out, library):
    """Assemble LookupV2/PatchV1 only after all 110 checkpoints converge."""
    source = admit_structure(structural_result, library)
    row = _read_test(latest, source, terminal=True)
    observations = []
    for ordinal in range(TOTAL - 1, -1, -1):
        path, report, _, _ = row
        if report["ordinal"] != ordinal:
            raise ValueError("All 110 consecutive completed Patch tests are required")
        observation_path = path.with_name("observation.json")
        if sha(observation_path) != report["observationSha256"]:
            raise ValueError("Stored Patch observation digest differs")
        observation = _read(observation_path)
        if (observation["ordinal"] != ordinal
                or observation["checkpointManifestSha256"] != report["checkpointManifestSha256"]):
            raise ValueError("Patch observation does not match the terminal checkpoint")
        completion = Completed(**observation["completion"])
        if completion != Completed(report["patchSteps"], report["completion"]["combined_error"],
                                    report["completion"]["threshold"]):
            raise ValueError("Patch observation convergence differs from the report")
        observations.append((SolvedPatchTest(**observation["record"]), completion, _link(path, report)))
        link = report["provenance"]["previous"]
        if ordinal:
            row = _linked_terminal(link, source)
        elif link is not None:
            raise ValueError("The first Patch test unexpectedly has a predecessor")
    observations.reverse()
    cases = []
    for case in range(11):
        subset = observations[10 * case:10 * case + 10]
        cases.append(CompletedPatchCase(case, tuple(r[0] for r in subset), tuple(r[1] for r in subset)))
    result = source.grid.render(CalculatedTgmEncoder(library), cases)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out / "calculated.tgm").write_bytes(result.tgm)
    (out / "runtime52.f32le").write_bytes(result.runtime52_f32le)
    report = dict(kind="qsa_grid_calculated", sourceOnly=True, nativeSolvedInputUsed=False,
        axes=result.axes, midDeflectionStepM=result.deflection_step, completedPatchTests=TOTAL,
        structuralIdentity=source.identity, patchAncestry=[row[2] for row in observations],
        files={name: sha(out / name) for name in ("calculated.tgm", "runtime52.f32le")},
        calculatedTgm=str((out / "calculated.tgm").resolve()), lookupReady=True,
        runtimeReady=False)
    write_report(out / "result.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("structural-result", "out", "library"):
        parser.add_argument("--" + name, type=Path, required=True)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--previous-report", type=Path)
    action.add_argument("--resume", type=Path, help="Partial result.json or its V6 checkpoint directory")
    action.add_argument("--export-latest", type=Path, help="Final Test 10/9 result.json")
    parser.add_argument("--max-steps", type=int, default=10000)
    parser.add_argument("--max-seconds", type=float, default=120.)
    args = parser.parse_args()
    common = dict(structural_result=args.structural_result, out=args.out, library=args.library)
    if args.export_latest is not None:
        report = export_grid_patch(**common, latest=args.export_latest)
        print(json.dumps({key: report[key] for key in ("kind", "calculatedTgm", "completedPatchTests")}))
    else:
        report = run_grid_patch(**common, previous_report=args.previous_report, resume=args.resume,
                                max_steps=args.max_steps, max_seconds=args.max_seconds)
        print(json.dumps({key: report[key] for key in ("kind", "status", "case", "test", "patchSteps")}))
