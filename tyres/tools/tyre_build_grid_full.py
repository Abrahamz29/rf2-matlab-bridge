"""MATLAB full-build coordinator for finite TGM structural grids."""
from contextlib import ExitStack
import json
import math
from pathlib import Path
from time import monotonic, sleep

from tyres.reconstruction.qsa_patch_resident import LEGACY_MAX_WORKERS, MAX_WORKERS, PatchWorkspaceLibrary
from tyres.tools import tyre_build_timeline as trace
from tyres.tools.tyre_build_backend import admit_source_model, sha
from tyres.tools.tyre_build_cli import live_grid_progress, write_report
from tyres.tools.tyre_build_cpu import physical_core_budget
from tyres.tools.tyre_build_full import _read_reference, _reference
from tyres.tools.tyre_build_grid import (
    FAST_FULL_MESH_LIMIT, axis_limit, run_grid, source_grid, structural_recovery,
    validate_structure_resume_step_limit, validate_structure_resume_time_scale,
)
from tyres.tools.tyre_build_grid_patch import (
    TESTS_PER_CASE, TOTAL, export_grid_patch, patch_step_limit, patch_time_scale_override,
    run_grid_patch, structural_patch_time_scale, validate_patch_time_scale,
)
from tyres.tools.tyre_build_grid_patch_resident import ResidentGridPatch


def _fast_structure(library):
    try:
        from tyres.tools.tyre_build_structure_mesh import load_source_preparation
    except (ImportError, OSError, ValueError, RuntimeError):
        return None, "fast_numpy_unavailable"
    preparation = load_source_preparation(library)
    return preparation, "" if preparation is not None else "fast_native_preparation_unavailable"


def _ultra_live_progress(path, report):
    """A Windows reader can briefly block replacement of the optional status file."""
    status = path.with_suffix(".progress.json")
    for delay in (.005, .015, .040, None):
        try:
            live_grid_progress(path, report)
            return
        except PermissionError as error:
            if (getattr(error, "winerror", None) not in (5, 32, 33)
                    or error.filename2 is None or Path(error.filename2) != status):
                raise
            if delay is not None:
                sleep(delay)


def build_grid_full(request, *, job, experimental_continuation=False, experimental_structure=False):
    with ExitStack() as lifetime:
        return _build_grid_full(request, job, lifetime, experimental_continuation, experimental_structure)


def _build_grid_full(request, job, lifetime, experimental_continuation, experimental_structure):
    started = monotonic()
    extra = set(request) - {"kind", "tgm", "nativeLibrary", "maxSteps", "maxSeconds",
                            "axisymmetricStepLimit", "physicalCores", "patchTimeScaleFactor",
                            "resumeFull", "patchWorkers", "structureWorkers", "solveMode",
                            "structureResumeTimeScaleFactor", "structureResumeStepLimit",
                            "patchCaseParallel", "patchPrefetchWorkers", "shortPatchConfirmation"}
    if extra or request.get("kind") != "qsa_full":
        raise ValueError(f"Unknown grid full-build options: {sorted(extra)}")
    model, conditions = source_grid(request["tgm"])
    admit_source_model(model, patch_sweep=True)
    if any(len(axis) < 2 for axis in model.axes.values()):
        raise ValueError("A finite full build requires two or more values on each structural axis. Use qsa_grid_structure for a diagnostic grid.")
    native_library = Path(request["nativeLibrary"]).resolve(strict=True)
    library_sha = sha(native_library)
    requested_mode = request.get("solveMode", "reference")
    if requested_mode not in ("reference", "fast", "ultra_fast"):
        raise ValueError("solveMode must be reference, fast or ultra_fast")
    ultra_requested = requested_mode == "ultra_fast"
    axis_steps = axis_limit(request)
    short_requested = request.get("shortPatchConfirmation", False)
    if type(short_requested) is not bool or ("shortPatchConfirmation" in request and not ultra_requested):
        raise ValueError("shortPatchConfirmation requires a boolean and solveMode=ultra_fast")
    short_effective = False
    short_reason = "patch_phase_not_started"
    if ultra_requested and experimental_continuation:
        raise ValueError("Ultra-Fast and the continuation experiment have different Patch solvers")
    if experimental_structure and not experimental_continuation:
        raise ValueError("Equilibrium structure is confined to the continuation experiment")
    accelerator = None
    ultra_fallback = ""
    if experimental_structure or ultra_requested:
        try:
            from tyres.tools.tyre_build_structure_equilibrium import StructureEquilibrium
            accelerator = StructureEquilibrium()
        except (ImportError, OSError):
            if not ultra_requested:
                raise
            ultra_fallback = "ultra_fast_numpy_scipy_unavailable"
    ultra_equilibrium = ultra_requested and accelerator is not None
    notify_progress = _ultra_live_progress if ultra_equilibrium else live_grid_progress
    patch_policy = "continuation" if experimental_continuation else "reference"
    if ultra_equilibrium:
        patch_policy = "equilibrium"
    parallel_requested = request.get("patchCaseParallel", False)
    if type(parallel_requested) is not bool:
        raise ValueError("patchCaseParallel must be a boolean")
    if parallel_requested and experimental_continuation:
        raise ValueError("Parallel Patch cases require the regular native integrator")
    parallel_cases = parallel_requested and patch_policy == "reference"
    total_budget = request.get("maxSeconds", 21600)
    if (type(total_budget) not in (int, float) or not math.isfinite(total_budget)
            or not 1 <= total_budget <= 86400):
        raise ValueError("Full tyreBuild maxSeconds must be in 1..86400")
    workers = request.get("patchWorkers", 4)
    structure_workers = request.get("structureWorkers", 4)
    limit = LEGACY_MAX_WORKERS if ultra_requested else MAX_WORKERS
    for name, count in (("patchWorkers", workers), ("structureWorkers", structure_workers)):
        if type(count) is not int or not 1 <= count <= limit:
            raise ValueError(f"Full tyreBuild {name} must be an integer in 1..{limit}")
    worker_count = max(workers, structure_workers)
    if worker_count > LEGACY_MAX_WORKERS:
        native_limit = PatchWorkspaceLibrary(native_library).max_workers
        if worker_count > native_limit:
            raise ValueError(f"Requested workers exceed this native library's limit of {native_limit}")
    cpu_budget = (lifetime.enter_context(physical_core_budget(request["physicalCores"], worker_count))
                  if "physicalCores" in request else None)
    default_prefetch_workers = 3 if short_requested and workers == LEGACY_MAX_WORKERS else 2
    prefetch_workers = request.get("patchPrefetchWorkers", min(default_prefetch_workers, workers - 1))
    if "patchPrefetchWorkers" in request and (
        not ultra_requested or not parallel_requested or type(prefetch_workers) is not int
        or not 1 <= prefetch_workers <= min(4, workers - 1)
    ):
        raise ValueError("patchPrefetchWorkers requires parallel Ultra-Fast and 1..4 spare Patch workers")
    job = Path(job).resolve()
    structure_ref = previous_ref = partial_ref = None
    structure = None
    patch_timing = dict(admissionSeconds=0., setupSeconds=0., solverSeconds=0.,
                        checkpointSeconds=0., observationSeconds=0., reductionSeconds=0.)
    patch_invocation_steps = 0
    patch_native_work_steps = 0
    patch_selections = dict(equilibrium=0, reference=0, unattempted=0)
    patch_workspace = {}
    scheduling = None
    equilibrium_prefetch = None
    source_preparation, mode_fallback = (
        _fast_structure(native_library)
        if requested_mode in ("fast", "ultra_fast") and accelerator is None else (None, "")
    )
    mode_fallback = ultra_fallback or mode_fallback
    mode = "fast" if source_preparation is not None else "reference"
    if ultra_equilibrium:
        mode = "ultra_fast"
    if experimental_continuation:
        requested_mode = mode = "experimental_continuation"
    recovery = requested_mode == mode == "fast"
    requested_patch_time_scale = (validate_patch_time_scale(request["patchTimeScaleFactor"])
                                  if "patchTimeScaleFactor" in request else None)
    resume_time_scale = (validate_structure_resume_time_scale(request["structureResumeTimeScaleFactor"])
                         if "structureResumeTimeScaleFactor" in request else None)
    resume_step_limit = (validate_structure_resume_step_limit(request["structureResumeStepLimit"])
                         if "structureResumeStepLimit" in request else None)
    if resume_step_limit is not None and resume_time_scale is None:
        raise ValueError("structureResumeStepLimit requires structureResumeTimeScaleFactor")
    if resume_time_scale is not None and (not recovery or not request.get("resumeFull")):
        raise ValueError("structureResumeTimeScaleFactor requires a regular Fast resumeFull")
    if recovery and "axisymmetricStepLimit" not in request:
        axis_steps = 1_200_000

    def time_left():
        return total_budget - (monotonic() - started)

    resume_unconverged_patch = False
    retained_patch_time_scale = None
    if request.get("resumeFull"):
        previous_path = Path(request["resumeFull"]).resolve(strict=True)
        prior = json.loads(previous_path.read_text(encoding="utf-8"))
        if prior.get("sourceSha256") != model.sha256:
            raise ValueError("Resume report source TGM differs")
        if prior.get("kind") == "qsa_grid_structure" and prior.get("status") in (
                "grid_structure_complete", "bounded_partial", "structure_unconverged"):
            if prior["provenance"]["nativeLibrarySha256"] != library_sha:
                raise ValueError("Resume report library differs")
            structure_ref, structure = _reference(previous_path), prior
        elif (prior.get("kind") == "qsa_full" and prior.get("gridWorkflow") is True
                and prior.get("status") in ("structural_partial", "structure_unconverged",
                                            "patch_partial", "patch_unconverged")
                and prior.get("nativeLibrarySha256") == library_sha):
            if prior.get("solveModeEffective", "reference") != mode:
                raise ValueError("Resume the full build with the same effective solve mode")
            if prior.get("shortPatchConfirmationRequested", False) != short_requested:
                raise ValueError("Resume with the original shortPatchConfirmation setting")
            if ultra_equilibrium and (prior.get("experimental") is not True
                                      or prior.get("patchStartPolicy") != patch_policy):
                raise ValueError("Ultra-Fast resume requires the original experimental Patch policy")
            structure_ref = prior["structuralResult"]
            _, structure = _read_reference(structure_ref["path"], structure_ref["sha256"])
            previous_ref = prior["patchProgress"]["completed"]
            partial_ref = prior["patchProgress"]["partial"]
            resume_unconverged_patch = prior["status"] == "patch_unconverged"
            retained_patch_time_scale = patch_time_scale_override(prior)
        else:
            raise ValueError("Expected a bounded full grid build or a verified grid structure report")

        provenance = structure["provenance"]
        recovery = structural_recovery(structure)
        if recovery != structural_recovery(provenance) or (recovery and requested_mode != "fast"):
            raise ValueError("Resume requires the original Fast structural recovery policy")
        previous_axis_steps = axis_limit(structure)
        if "axisymmetricStepLimit" not in request:
            axis_steps = previous_axis_steps
        if axis_steps != previous_axis_steps and (not recovery or axis_steps < previous_axis_steps
                                                  or structure["status"] == "grid_structure_complete"):
            raise ValueError("Only a regular Fast structure in progress can extend its axisymmetricStepLimit")
        if structure["status"] == "structure_unconverged":
            within_limit = (structure["currentTestSteps"] < (resume_step_limit or FAST_FULL_MESH_LIMIT)
                            if structure["currentTestIndex"] % 5 >= 3
                            else axis_steps > previous_axis_steps)
            if not recovery or not within_limit:
                raise ValueError("The unconverged structural test has no remaining steps under the current policy")
        if ("structuralEquilibrium" in provenance) != (accelerator is not None):
            raise ValueError("Resume requires the same regular or experimental structural solver")
        if "structuralSourcePreparation" in provenance and source_preparation is None:
            raise ValueError("Fast grid resume requires the original native source preparation library")
        if "structuralSourcePreparation" not in provenance:
            source_preparation = None

    def last_patch(reference):
        return _read_reference(reference["path"], reference["sha256"]) if reference else (None, None)

    complete_path, complete_test = last_patch(previous_ref)
    partial_path, partial_test = last_patch(partial_ref)
    if resume_unconverged_patch and (not recovery or not partial_test
            or partial_test["patchSteps"] >= patch_step_limit(
                partial_test["provenance"]["grid"], partial_test["ordinal"])):
        raise ValueError("The unconverged Patch test has no remaining steps under the current policy")
    resumed_patch = partial_test or complete_test
    time_scale_override = (requested_patch_time_scale if requested_patch_time_scale is not None
                           else retained_patch_time_scale)
    if resumed_patch is not None:
        retained = patch_time_scale_override(resumed_patch["provenance"]["grid"])
        if time_scale_override != retained and time_scale_override is not None:
            raise ValueError("Resume requires the original explicit Patch time scale")
        time_scale_override = retained
    if time_scale_override is not None and not recovery:
        raise ValueError("patchTimeScaleFactor requires the regular Fast solve mode")
    use_structural_time_scale = recovery and (
        resumed_patch is None or "patchTimeScaleFactor" in resumed_patch["provenance"]["grid"])
    patch_time_scale_factor = time_scale_override if time_scale_override is not None else 1.
    if short_requested and resumed_patch is not None:
        short_effective = "shortPatchConfirmation" in resumed_patch["provenance"]["grid"]
        short_reason = "" if short_effective else "short_confirmation_backend_unavailable"
    if ultra_equilibrium and any(
        entry and entry["provenance"]["grid"].get("patchStartPolicy") != patch_policy
        for entry in (complete_test, partial_test)
    ):
        raise ValueError("Ultra-Fast resume requires equilibrium Patch checkpoints")
    initial_completed = complete_test["ordinal"] + 1 if complete_test else 0
    initial_partial = partial_ref
    pool = None
    if ultra_equilibrium and parallel_requested and prefetch_workers and resumed_patch is None:
        from tyres.tools.tyre_build_ultra_prefetch import WarmPatchWorkers

        try:
            pool = lifetime.enter_context(WarmPatchWorkers(native_library, prefetch_workers, started + total_budget))
        except (OSError, ValueError, RuntimeError) as error:
            trace.mark("worker.prewarm_failed", reason=str(error)[:200])

    def result(status, output=None):
        elapsed = monotonic() - started
        patch_test_count = complete_test["ordinal"] + 1 if complete_test else 0
        value = dict(structure, kind="qsa_full", gridWorkflow=True, status=status,
            invocationSteps=structure_invocation_steps, runtimeReady=False, lookupReady=False,
            structuralResult=structure_ref, nativeLibrarySha256=library_sha,
            completedPatchTestCount=patch_test_count, fullBuildSeconds=elapsed,
            elapsedSeconds=elapsed, calculatedTgm=None,
            patchInvocationSteps=patch_invocation_steps, patchTiming=dict(patch_timing),
            patchWorkspace=dict(patch_workspace),
            solveModeRequested=requested_mode, solveModeEffective=mode, solveModeFallbackReason=mode_fallback,
            patchProgress=dict(completed=previous_ref, partial=partial_ref),
            limitations=["The full build uses the TGM source mesh, materials and declared QSA axes.",
                         "The coupled tyreTest engine currently admits its verified R1 construction."])
        if cpu_budget is not None:
            value["cpuBudget"] = dict(cpu_budget, patchWorkers=workers, structureWorkers=structure_workers)
        if short_requested:
            value.update(shortPatchConfirmationRequested=True, shortPatchConfirmationEffective=short_effective,
                         shortPatchConfirmationFallbackReason=short_reason if ultra_equilibrium else mode_fallback)
        if patch_time_scale_factor < 1. or time_scale_override is not None:
            value["patchTimeScaleFactor"] = patch_time_scale_factor
        if time_scale_override is not None:
            value["patchTimeScaleOverride"] = True
        if patch_policy != "reference":
            value.update(patchStartPolicy=patch_policy, patchNativeWorkSteps=patch_native_work_steps,
                         patchInitialCompletedTestCount=initial_completed, patchInitialPartial=initial_partial)
        if ultra_equilibrium:
            value.update(experimental=True, patchEquilibriumSelections=dict(patch_selections))
            value["limitations"].append("Experimental equilibrium requires independent structural and driving comparisons.")
        if experimental_continuation:
            value["limitations"].append("Experimental continuation requires independent endpoint comparison.")
        if parallel_requested:
            dispatch = equilibrium_prefetch if ultra_equilibrium else scheduling
            value["patchCaseScheduling"] = (dispatch.report() if dispatch is not None else
                dict(requested=True, enabled=False, fallbackReason="patch_phase_not_started"))
        if output:
            value.update(lookupReady=output["lookupReady"], calculatedTgm=output["calculatedTgm"],
                         calculatedTgmSha256=output["files"]["calculated.tgm"],
                         runtime52=str(job / "calculated" / "runtime52.f32le"),
                         runtime52Sha256=output["files"]["runtime52.f32le"],
                         calculatedOutput=_reference(job / "calculated" / "result.json"))
        return value

    structure_invocation_steps = 0
    if resume_time_scale is not None and (not recovery or structure["status"] == "grid_structure_complete"):
        raise ValueError("structureResumeTimeScaleFactor requires a regular Fast structure in progress")
    if structure is None or structure["status"] != "grid_structure_complete":
        prior_time_scales = structure["provenance"].get("structuralTimeScaleOverrides") if structure else None
        options = dict(kind="qsa_grid_structure", tgm=model.source, nativeLibrary=str(native_library),
                       maxSeconds=max(1., time_left()), maxSteps=request.get("maxSteps", 1000000),
                       structureWorkers=structure_workers, axisymmetricStepLimit=axis_steps)
        if structure and structure.get("checkpointDirectory"):
            options["resumeCheckpoint"] = structure["checkpointDirectory"]
        path = job / "structure.json"
        with trace.span("structure", process_cpu=True, workers=structure_workers):
            structure = run_grid(options, checkpoint_dir=job / "structure.checkpoint",
                progress=lambda report: notify_progress(path, report), accelerator=accelerator,
                source_preparation=source_preparation, convergence_recovery=recovery,
                prior_time_scale_overrides=prior_time_scales, resume_time_scale=resume_time_scale,
                resume_step_limit=resume_step_limit)
        structure_invocation_steps = structure["invocationSteps"]
        write_report(path, structure)
        structure_ref = _reference(path)
    if structure["status"] != "grid_structure_complete":
        return result("structure_unconverged" if structure["status"] == "structure_unconverged"
                      else "structural_partial")
    if len(structure["completedTests"]) != 5 * len(conditions):
        raise ValueError("Structural result does not cover the complete grid")
    if use_structural_time_scale and time_scale_override is None:
        patch_time_scale_factor = structural_patch_time_scale(structure["completedTests"])

    completed = initial_completed
    if not 0 <= completed <= TOTAL or (partial_test and partial_test["ordinal"] != completed):
        raise ValueError("Patch resume position differs from its completed predecessor")
    segment = 0
    unconverged = False
    if completed < TOTAL and time_left() >= 1:
        patch_start = monotonic()
        with ExitStack() as stack:
            with trace.span("patch.resident_session", process_cpu=True):
                session = stack.enter_context(ResidentGridPatch(structure_ref["path"], native_library,
                                                 workers=workers, start_policy=patch_policy,
                                                 short_patch_confirmation=short_requested and ultra_equilibrium,
                                                 use_structural_time_scale=use_structural_time_scale,
                                                 time_scale_override=time_scale_override))
            if short_requested:
                short_effective = "shortPatchConfirmation" in session.source.identity
                short_reason = "" if short_effective else "short_confirmation_backend_unavailable"
            checkpoint_writer = None
            if parallel_cases:
                from tyres.tools.tyre_build_parallel_cases import ParallelPatchCases
                scheduling = stack.enter_context(ParallelPatchCases(session, structure_ref["path"],
                    native_library, workers=workers, deadline=started + total_budget))
            if ultra_equilibrium and parallel_requested:
                from tyres.tools.tyre_build_ultra_prefetch import UltraPatchPrefetch

                equilibrium_prefetch = stack.enter_context(UltraPatchPrefetch(
                    session, structure_ref["path"], pool, workers=workers,
                    deadline=started + total_budget))
            if ultra_equilibrium and workers >= 4 and session.source.workspace.fast_io is not None:
                from tyres.tools.tyre_build_patch_ultra_v6 import UltraV6Writer

                checkpoint_writer = stack.enter_context(UltraV6Writer(session.source.workspace.fast_io,
                                                                      workers=workers))
            patch_timing["admissionSeconds"] = monotonic() - patch_start
            while completed < TOTAL and time_left() >= 1:
                run_path = job / "patch" / f"segment-{segment:04d}"
                patch = None
                if scheduling is not None:
                    patch = scheduling.try_publish(completed, run_path, previous_report=complete_path,
                                                   resume=partial_path)
                if patch is None:
                    if time_left() < 1:
                        break
                    if scheduling is not None:
                        session.set_workers(scheduling.foreground_workers())
                    case, depth = divmod(completed, TESTS_PER_CASE)
                    with trace.test(completed, case, depth):
                        trace.mark("patch.release")
                        with trace.span("patch.test", process_cpu=True):
                            patch = run_grid_patch(structural_result=structure_ref["path"], out=run_path,
                                library=native_library, previous_report=complete_path, resume=partial_path,
                                max_steps=session.step_limit(completed),
                                max_seconds=max(1., min(7200., time_left())), session=session,
                                checkpoint_writer=checkpoint_writer)
                        trace.mark("patch.retrieve", status=patch["status"], native_steps=patch["invocationSteps"])
                path = run_path / "result.json"
                if patch["ordinal"] != completed:
                    raise ValueError("Patch solver returned an unexpected ordinal")
                patch_invocation_steps += patch["invocationSteps"]
                if experimental_continuation:
                    patch_native_work_steps += patch["nativeWorkSteps"]
                if ultra_equilibrium:
                    trial = patch.get("equilibrium")
                    selection = trial["selected"] if trial else "unattempted"
                    pilot_steps = trial["pilotSteps"] if trial else 0
                    accepted = selection == "equilibrium"
                    if (selection not in patch_selections or type(pilot_steps) is not int
                            or pilot_steps < 0 or (pilot_steps % 100 and not (
                                short_effective and accepted and patch["invocationSteps"] in (20, 40)
                                and (pilot_steps - patch["invocationSteps"]) % 100 == 0))
                            or (accepted and (not patch["complete"] or pilot_steps < patch["invocationSteps"]))):
                        raise ValueError("Equilibrium candidate returned inconsistent native step accounting")
                    patch_native_work_steps += pilot_steps + (0 if accepted else patch["invocationSteps"])
                    if patch["complete"]:
                        patch_selections[selection] += 1
                for key, seconds in patch["timing"].items():
                    patch_timing[key] += seconds
                patch_workspace = dict(session.stats)
                if patch["complete"]:
                    complete_path, complete_test, previous_ref = path, patch, _reference(path)
                    partial_path, partial_ref = None, None
                    completed += 1
                else:
                    partial_path, partial_ref = path, _reference(path)
                if patch["status"] == "patch_test_unconverged":
                    unconverged = True
                    break
                with trace.span("patch.live_progress", ordinal=patch["ordinal"]):
                    notify_progress(job / "full.json", result("patch_partial"))
                trace.resources()
                trace.flush()
                segment += 1
    if unconverged:
        return result("patch_unconverged")
    if completed < TOTAL or time_left() < 1:
        return result("patch_partial")
    reduction_start = monotonic()
    output = export_grid_patch(structural_result=structure_ref["path"], latest=complete_path,
                               out=job / "calculated", library=native_library, start_policy=patch_policy)
    patch_timing["reductionSeconds"] = monotonic() - reduction_start
    return result("grid_lookup_complete", output)
