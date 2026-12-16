"""Verify and compare two complete source-only finite-grid QSA builds.

The read-only inputs are the full result reports and their original linked
artifacts. --library is the verification renderer. It can differ from either
solver binary. --drive-suite supplies explicit tyreTest cases and constructor
policy; a missing suite leaves transient behaviour untested.
"""

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]
from compare_calculated_grid_native import _compare
from runtime_calculated_model import PATCH_NAMES
from tyres.reconstruction.native_calculated_output import CalculatedTgmEncoder, Completed
from tyres.reconstruction.qsa_automated import structural_settings
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.reconstruction.qsa_compliance import (
    PACKED_INVERSE_INDICES,
    RingObservation,
    compliance_from_tests,
    initial_compliance,
)
from tyres.reconstruction.qsa_multipoint import (
    CompletedPatchCase,
    MultipointQsaGrid,
    point_from_completed_tests,
)
from tyres.reconstruction.qsa_patch_case_producer import SolvedPatchTest
from tyres.reconstruction.tgm_input import AXIS_KEYS
from tyres.tools import tyre_build_grid as structure
from tyres.tools import tyre_build_grid_patch as patch
from tyres.tools.tyre_build_backend import source_controls, vectors_sha


def read(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def bound(link):
    path = Path(link["path"]).resolve(strict=True)
    if digest(path) != link["sha256"]:
        raise ValueError(f"Linked artifact changed: {path}")
    return path, read(path)


def _sha256(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _solver_inventory(identity, modules):
    sources = identity.get("sources", {})
    if not all(_sha256(sources.get(f"tyres/tools/tyre_build_patch_{name}.py")) for name in modules):
        raise ValueError("Missing or invalid experimental Patch source identity")
    versions = identity.get("patchSolverLibraries", {})
    if any(name not in versions or (versions[name] is not None and not isinstance(versions[name], str))
           for name in ("numpy", "scipy")):
        raise ValueError("Missing or invalid experimental Patch library inventory")
    keys = ("staticLibrarySha256", "staticManifestSha256")
    if any(k in versions for k in keys) and not all(_sha256(versions.get(k)) for k in keys):
        raise ValueError("Incomplete experimental native library identity")
    tangent = "tyres/tools/tyre_build_patch_tangent.py"
    tangent_keys = ("tangentLibrarySha256", "tangentManifestSha256")
    if tangent in sources or any(k in versions for k in tangent_keys):
        if (identity.get("patchStartPolicy") != "equilibrium" or not _sha256(sources.get(tangent))
                or not all(_sha256(versions.get(k)) for k in tangent_keys)):
            raise ValueError("Incomplete analytical tangent identity")
    parallel_sources = ("tyres/tools/tyre_build_patch_normal_parallel.py",
                        "tyres/tools/tyre_build_patch_normal_runtime.py",
                        "tyres/tools/tyre_build_ultra_cli.py")
    parallel_runtime = "normalParallelRuntimeSha256"
    if parallel_runtime in versions or any(path in sources for path in parallel_sources):
        if (identity.get("patchStartPolicy") != "equilibrium"
                or not all(_sha256(sources.get(path)) for path in parallel_sources)
                or not all(_sha256(versions.get(k)) for k in
                           (parallel_runtime, "staticPoolLibrarySha256", "staticPoolManifestSha256"))):
            raise ValueError("Incomplete parallel normal prediction identity")


def _continuation_policy(report, identity):
    mode = "experimental_continuation"
    labels = (
        report.get("solveModeRequested") == mode,
        report.get("solveModeEffective") == mode,
        report.get("patchStartPolicy") == "continuation",
        identity.get("patchStartPolicy") == "continuation",
    )
    if any(labels) and not all(labels):
        raise ValueError("Continuation mode differs between full result and Patch identity")
    if all(labels):
        _solver_inventory(identity, ("continuation", "equilibrium", "reuse", "static"))
    return all(labels)


def _experimental_policy(report, identity, st):
    recovery = patch.structural_recovery(report, identity, st, st["provenance"])
    continuation = _continuation_policy(report, identity)
    if "shortPatchConfirmation" in identity:
        if (report.get("shortPatchConfirmationRequested") is not True
                or report.get("shortPatchConfirmationEffective") is not True
                or report.get("shortPatchConfirmationFallbackReason") != ""):
            raise ValueError("Short Patch full result differs from the solver bound in its checkpoints")
    elif report.get("shortPatchConfirmationRequested") is True:
        if (report.get("solveModeRequested") != "ultra_fast"
                or report.get("shortPatchConfirmationEffective") is not False
                or report.get("shortPatchConfirmationFallbackReason") not in
                    ("short_confirmation_backend_unavailable", "ultra_fast_numpy_scipy_unavailable")):
            raise ValueError("Invalid fallback from requested short Patch confirmation")
    elif any(key in report for key in ("shortPatchConfirmationEffective", "shortPatchConfirmationFallbackReason")):
        raise ValueError("Unrequested short Patch confirmation diagnostics")
    requested, effective = report.get("solveModeRequested"), report.get("solveModeEffective")
    if recovery and (requested != "fast" or effective != "fast" or identity.get("patchStartPolicy") is not None
                     or "structuralEquilibrium" in st or "structuralEquilibrium" in st["provenance"]):
        raise ValueError("Structural recovery requires the regular Fast solve mode")
    if requested == "ultra_fast" and effective in ("fast", "reference"):
        experimental_fields = ("experimental", "patchStartPolicy", "patchEquilibriumSelections", "patchNativeWorkSteps",
                               "patchInitialCompletedTestCount", "patchInitialPartial", "structuralEquilibrium")
        if (report.get("solveModeFallbackReason") != "ultra_fast_numpy_scipy_unavailable"
                or any(k in report for k in experimental_fields) or identity.get("patchStartPolicy") is not None
                or "structuralEquilibrium" in st["provenance"] or "structuralEquilibrium" in st):
            raise ValueError("Ultra-fast dependency fallback must identify the regular solver that ran")
        return None
    labels = (requested == "ultra_fast", effective == "ultra_fast",
              report.get("experimental") is True, report.get("patchStartPolicy") == "equilibrium")
    if not any(labels) and "patchEquilibriumSelections" not in report:
        # Archived equilibrium exports predate the public mode and its invocation ledger.
        return "continuation" if continuation else None
    if not all(labels) or identity.get("patchStartPolicy") != "equilibrium" or report.get("solveModeFallbackReason", ""):
        raise ValueError("Ultra-fast mode differs between full result and Patch identity")
    _solver_inventory(identity, ("equilibrium", "reuse", "static"))
    stats = st.get("structuralEquilibrium")
    solver = st["provenance"].get("structuralEquilibrium")
    if (not isinstance(solver, dict) or not isinstance(stats, dict) or stats.get("identity") != solver
            or report.get("structuralEquilibrium") != stats or st.get("engine") != "native_verified_equilibrium_structure"
            or solver.get("method") != "banded_and_fourier_newton_with_native_confirmation"
            or not _sha256(solver.get("solverSha256")) or solver.get("axisGateSteps") != 1000
            or solver.get("fullGateSteps") != 100):
        raise ValueError("Ultra-fast structural equilibrium identity differs from its report")
    return "equilibrium"


def _continuation_steps(entry, accepted_ancestors, *, policy="continuation"):
    """Audit the diagnostic against the position selection bound into the V6 manifest."""
    prov, proof = entry["provenance"], entry["positionSelection"]
    ordinal, case, test = entry["ordinal"], entry["case"], entry["test"]
    invocation, steps = entry["invocationSteps"], entry["patchSteps"]
    resumed = entry["resumedFromManifestSha256"]
    short = False
    if policy == "equilibrium" and entry["complete"] and steps in (20, 40):
        from tyres.tools.tyre_build_short_confirmation import validate_short_report
        short = validate_short_report(entry)
    if (type(invocation) is not int or type(steps) is not int or not 0 < invocation <= steps
            or ((resumed is None) != (steps == invocation)) or (resumed is not None and not _sha256(resumed))):
        raise ValueError(f"Invalid fresh/resumed Patch step counts at {ordinal}")
    expected_status = ("patch_test_complete" if entry["complete"] else
                       "patch_test_unconverged" if steps == patch.STEPS_PER_TEST else "bounded_partial")
    if entry["status"] != expected_status:
        raise ValueError(f"Patch status differs from the native checkpoint at {ordinal}")
    branch = prov["positionBranch"]
    if (branch != proof["branch"] or not _sha256(proof["selected_sha256"])
            or prov["selectedPositionsSha256"] != proof["selected_sha256"]
            or (proof["case"], proof["test"]) != (case, test)
            or proof["structural_test_count"] != prov["grid"]["structuralTests"]
            or proof["requested_auto_id"] != prov["grid"]["structuralTests"] + ordinal):
        raise ValueError(f"Patch position proof differs from its V6 identity at {ordinal}")
    diag = entry.get("equilibrium")
    pilot = 0
    selected = "unattempted"
    if diag is not None:
        selected, pilot = diag["selected"], diag["pilotSteps"]
        method = ("fixed_control_patch_continuation_v1" if policy == "continuation"
                  else "sparse_patch_equilibrium_reuse_v1")
        if (resumed is not None or diag.get("method") != method
                or selected not in ("reference", "equilibrium") or type(pilot) is not int
                or pilot < 0 or (pilot % 100 and not (short and (pilot - steps) % 100 == 0))):
            raise ValueError(f"Invalid {policy} attempt at {ordinal}")
        versions = prov["grid"]["patchSolverLibraries"]
        if "analyticalTangents" in diag:
            count, error = diag["analyticalTangents"], diag.get("latestAnalyticalDerivativeRelativeError")
            if (policy != "equilibrium" or not _sha256(versions.get("tangentLibrarySha256"))
                    or type(count) is not int or count < 1 or type(error) not in (int, float)
                    or not 0. <= error <= 1.0e-3):
                raise ValueError(f"Unverified analytical tangent at {ordinal}")
        for package in ("numpy", "scipy"):
            field = package + "Version"
            if selected == "equilibrium" or field in diag:
                if not diag.get(field) or diag[field] != versions.get(package):
                    raise ValueError(f"Continuation {package} differs from its bound library at {ordinal}")
        if policy == "continuation" and (diag.get("positionSource") == "published" or
                "positionSourceOrdinal" in diag or "positionSourceReportSha256" in diag):
            index = diag.get("positionSourceOrdinal")
            if (diag.get("positionSource") != "published" or type(index) is not int
                    or index not in accepted_ancestors or index >= ordinal
                    or diag.get("positionSourceReportSha256") != accepted_ancestors[index]):
                raise ValueError(f"Unverified continuation position ancestor at {ordinal}")
        if policy == "continuation" and "factorSourceOrdinal" in diag:
            index = diag["factorSourceOrdinal"]
            if type(index) is not int or index not in accepted_ancestors or index >= ordinal:
                raise ValueError(f"Unverified continuation factor ancestor at {ordinal}")
        if policy == "equilibrium" and diag.get("candidateBasis") == "cross_condition_inverse":
            index = diag.get("predictionAnchorOrdinal")
            anchor_sha = diag.get("predictionAnchorReportSha256")
            if (not case or type(index) is not int or index != test
                    or not _sha256(anchor_sha) or accepted_ancestors.get(index) != anchor_sha):
                raise ValueError(f"Unverified normal-prediction ancestor at {ordinal}")
        if diag.get("candidateBasis") == "prefetched_independent_static":
            anchor = diag.get("prefetchAnchorOrdinal")
            anchor_sha = diag.get("prefetchAnchorReportSha256")
            implementation = prov["grid"]["sources"].get("tyres/tools/tyre_build_ultra_prefetch.py")
            if (policy != "equilibrium" or not case or type(anchor) is not int or anchor != 0
                    or not _sha256(anchor_sha) or accepted_ancestors.get(anchor) != anchor_sha
                    or not _sha256(implementation) or not _sha256(diag.get("staticCoefficientsSha256"))):
                raise ValueError(f"Unverified static-prefetch ancestor or solver at {ordinal}")
    accepted = selected == "equilibrium"
    if accepted:
        completion = entry["completion"]
        if (branch != "certified_patch_equilibrium" or not entry["complete"] or (steps != 100 and not short)
                or pilot < steps or diag.get("nativeResidualN") != completion["combined_error"]
                or diag.get("nativeThresholdN") != completion["threshold"]
                or not math.isfinite(completion["combined_error"])
                or completion["combined_error"] > completion["threshold"]):
            raise ValueError(f"Continuation selection lacks its native completion at {ordinal}")
    elif branch not in (
        ("fresh_test0",) if test == 0 else
        ("restored_latest_test1",) if test == 1 else
        ("extrapolated_two_terminal", "restored_latest_cache_fallback")
    ):
        raise ValueError(f"Fallback did not select the original Patch position branch at {ordinal}")
    expected_work = pilot + (0 if accepted else invocation)
    if policy == "continuation" and (type(entry.get("nativeWorkSteps")) is not int or
                                      entry["nativeWorkSteps"] != expected_work):
        raise ValueError(f"Native Patch work differs from accepted and discarded steps at {ordinal}")
    return selected, invocation, expected_work


def _continuation_work(path, report, source, terminals, accepted, links, *, policy="continuation"):
    """Replay the current invocation's ledger up to the report's last published segment."""
    initial_count = report.get("patchInitialCompletedTestCount")
    count_done = report.get("completedPatchTestCount")
    if (type(initial_count) is not int or type(count_done) is not int
            or not 0 <= initial_count <= count_done <= patch.TOTAL or len(links) != count_done):
        raise ValueError("Invalid initial or terminal Patch prefix length")
    previous = links[initial_count - 1] if initial_count else None
    tip, partial_tip = (report["patchProgress"][name] for name in ("completed", "partial"))
    expected_tip = {"path": links[-1]["report"], "sha256": links[-1]["reportSha256"]} if links else None
    if tip != expected_tip:
        raise ValueError("Phase progress differs from its last terminal")
    base = path.parent / "patch"
    endpoint = partial_tip or tip
    segment_paths = []
    if endpoint and Path(endpoint["path"]).resolve().parent.parent == base:
        end_path = Path(endpoint["path"]).resolve()
        segment_index = int(end_path.parent.name.removeprefix("segment-"))
        if not 0 <= segment_index or end_path != base / f"segment-{segment_index:04d}" / "result.json":
            raise ValueError("Unexpected segment path in Patch phase progress")
        segment_paths = sorted(p for p in base.glob("segment-*/result.json")
                               if int(p.parent.name.removeprefix("segment-")) <= segment_index)
        if len(segment_paths) != segment_index + 1 or any(
                p != base / f"segment-{i:04d}" / "result.json" for i, p in enumerate(segment_paths)):
            raise ValueError("Gap in Patch phase segments")
    partial = None
    initial_partial = report.get("patchInitialPartial")
    if policy == "equilibrium":
        if "patchInitialPartial" not in report or (initial_partial is not None and (
                not isinstance(initial_partial, dict) or not _sha256(initial_partial.get("sha256"))
                or not isinstance(initial_partial.get("path"), str))):
            raise ValueError("Invalid initial partial in ultra-fast Patch invocation")
    if initial_partial:
        partial_path, _ = bound(initial_partial)
        _, partial, _, _ = patch._read_test(partial_path, source, terminal=False)
        if partial["ordinal"] != initial_count or partial["provenance"]["previous"] != previous:
            raise ValueError("Initial partial comes from a different Patch phase")
    committed = work = 0
    selections = dict(equilibrium=0, reference=0, unattempted=0)
    completed = initial_count
    for p in segment_paths:
        cached = terminals.get(p)
        if cached is None:
            _, entry, _, _ = patch._read_test(p, source, terminal=False)
            _, count, actual = _continuation_steps(entry, accepted, policy=policy)
        else:
            entry, count, actual = cached
        if partial is not None and (
            entry["resumedFromManifestSha256"] != partial["checkpointManifestSha256"]
            or entry["ordinal"] != partial["ordinal"]
            or entry["patchSteps"] != partial["patchSteps"] + count
        ):
            raise ValueError("Resumed segment differs from its preceding partial checkpoint")
        if entry["ordinal"] != completed or entry["provenance"]["previous"] != previous:
            raise ValueError("Segment predecessor differs from the last published terminal")
        if partial is None and entry["resumedFromManifestSha256"] is not None:
            raise ValueError("Unexpected partial checkpoint after a terminal")
        partial = None if entry["complete"] else entry
        if entry["complete"]:
            previous = patch._link(p, entry)
            if completed >= len(links) or previous != links[completed]:
                raise ValueError("Local invocation terminal missing from the exported prefix")
            completed += 1
            selections[(entry.get("equilibrium") or {}).get("selected", "unattempted")] += 1
        committed += count
        work += actual
    if partial is not None and partial_tip is not None:
        partial_path, partial_report = bound(partial_tip)
        if partial != partial_report or (segment_paths and segment_paths[-1] != partial_path):
            raise ValueError("Progress does not name its actual partial checkpoint")
    if ((partial is None) != (partial_tip is None) or completed != count_done
            or type(report.get("patchInvocationSteps")) is not int
            or type(report.get("patchNativeWorkSteps")) is not int
            or committed != report["patchInvocationSteps"] or work != report["patchNativeWorkSteps"]):
        raise ValueError("Full report differs from the Patch invocation step ledger")
    summary = dict(initialCompletedTests=initial_count, completedTests=count_done, segments=len(segment_paths),
                   committedSteps=committed, nativeWorkSteps=work, discardedPilotSteps=work - committed)
    if policy == "equilibrium":
        claimed = report.get("patchEquilibriumSelections")
        if (not isinstance(claimed, dict) or claimed != selections
                or any(type(v) is not int for v in claimed.values())):
            raise ValueError("Ultra-fast selections differ from this invocation's completed Patch segments")
        summary["terminalSelections"] = selections
    return summary


def verify_continuation_phase(path, expected_source):
    """Audit the published Patch prefix of a bounded job without claiming an exported endpoint."""
    return _verify_experimental_phase(path, expected_source, "continuation")


def verify_ultra_fast_phase(path, expected_source):
    """Audit the equilibria and current-invocation ledger of a bounded public ultra-fast job."""
    return _verify_experimental_phase(path, expected_source, "equilibrium")


def _verify_experimental_phase(path, expected_source, policy):
    path = Path(path).resolve(strict=True)
    report = read(path)
    if (report.get("kind") != "qsa_full" or report.get("status") not in ("patch_partial", "patch_unconverged")
            or report.get("lookupReady") is not False or report.get("calculatedTgm") is not None
            or report.get("gridWorkflow") is not True or report.get("nativeSolvedInputUsed") is not False):
        raise ValueError("Expected bounded, unexported Patch phase")
    _, st = bound(report["structuralResult"])
    model, conditions = structure.source_grid(report["sourceTgm"])
    if (digest(expected_source) != model.sha256 or report["sourceSha256"] != model.sha256
            or st["sourceSha256"] != model.sha256 or st["conditions"] != list(conditions)
            or st["status"] != "grid_structure_complete" or st["provenance"] != report["provenance"]
            or st["currentTestIndex"] != 5 * len(conditions)
            or len(st["completedTests"]) != st["currentTestIndex"]
            or report["completedTests"] != st["completedTests"]):
        raise ValueError("Phase structure or expected source differs")
    tip, partial = (report["patchProgress"][name] for name in ("completed", "partial"))
    if not (tip or partial):
        raise ValueError("No published Patch checkpoint to audit")
    _, last = bound(partial or tip)
    if ((report["status"] == "patch_unconverged") != (last["status"] == "patch_test_unconverged")
            or (partial is None) != last["complete"]):
        raise ValueError("Phase status differs from the last published Patch checkpoint")
    cid = last["provenance"]["grid"]
    if (_experimental_policy(report, cid, st) != policy or cid["tgm_sha256"] != model.sha256
            or cid["structuralTests"] != len(conditions) * 5
            or cid["structuralResultSha256"] != report["structuralResult"]["sha256"]
            or cid["structuralManifestSha256"] != digest(Path(st["checkpointDirectory"]) / "manifest.json")
            or cid["nativeLibrarySha256"] != report["nativeLibrarySha256"]
            or cid["nativeLibrarySha256"] != st["provenance"]["nativeLibrarySha256"]):
        raise ValueError("Phase checkpoint solver, source or structural binding differs")
    grid = (_verified_grid(model, conditions, st["completedTests"]) if policy == "equilibrium" else
            SimpleNamespace(model=model))
    source = SimpleNamespace(identity=cid, grid=grid)
    count = report["completedPatchTestCount"]
    if type(count) is not int or not 0 <= count <= patch.TOTAL:
        raise ValueError("Invalid completed Patch prefix")
    entries = []
    link = {"report": tip["path"], "reportSha256": tip["sha256"]} if tip else None
    for ordinal in range(count - 1, -1, -1):
        if not link:
            raise ValueError("Missing terminal in Patch phase")
        row = patch._read_test(link["report"], source, terminal=True)
        p, entry = row[:2]
        actual = patch._link(p, entry)
        if (entry["ordinal"] != ordinal or any(actual[k] != v for k, v in link.items())
                or digest(p.with_name("observation.json")) != entry["observationSha256"]):
            raise ValueError("Invalid terminal in Patch phase")
        if policy == "equilibrium":
            patch._terminal_positions(row, source)
        entries.append((p, entry, actual))
        link = entry["provenance"]["previous"]
    if link is not None:
        raise ValueError("Unexpected predecessor before first Patch phase")
    accepted, terminals, links = {}, {}, []
    for p, entry, link in reversed(entries):
        selected, steps, work = _continuation_steps(entry, accepted, policy=policy)
        if selected == "equilibrium":
            accepted[entry["ordinal"]] = link["reportSha256"]
        terminals[p] = entry, steps, work
        links.append(link)
    result = dict(sourceSha256=model.sha256, status=report["status"], lookupReady=False,
                  acceptedTerminals=len(accepted), invocation=_continuation_work(
                      path, report, source, terminals, accepted, links, policy=policy))
    if policy == "equilibrium":
        result.update(experimental=True, patchStartPolicy=policy, verifiedTerminalResiduals=len(links))
    return result


def metric(reference, candidate, code="d"):
    """Scale each channel by its own reference peak. Keep zero baselines explicit."""
    ref, new = tuple(reference), tuple(candidate)
    result = _compare(new, ref, code)
    at = result["maxAbsErrorAt"]
    result["maxAbsErrorAt"] = dict(
        index=at["index"], reference=at["native"], candidate=at["actual"], absError=at["absError"]
    )
    peak = max(map(abs, ref))
    result["referenceScale"] = peak
    ratio = result["maxAbsError"] / peak if peak else None
    result["maxAbsErrorOverReferenceScale"] = ratio if ratio is not None and math.isfinite(ratio) else None
    result["changedAtZeroReference"] = sum(x == 0.0 and y != 0.0 for x, y in zip(ref, new))
    rel_at = None
    overflow = 0
    for i, (x, y) in enumerate(zip(ref, new)):
        if x:
            relative = abs(y - x) / abs(x)
            if not math.isfinite(relative):
                overflow += 1
            elif rel_at is None or relative > rel_at["error"]:
                rel_at = dict(index=i, reference=x, candidate=y, error=relative)
    result["largestFiniteRelativeAt"] = rel_at
    result["maxFiniteRelativeError"] = rel_at["error"] if rel_at else None
    result["relativeOverflowCount"] = overflow
    return result


def columns(reference, candidate, labels, code="d"):
    return {
        name: metric(a, b, code)
        for name, a, b in zip(labels, zip(*reference, strict=True), zip(*candidate, strict=True), strict=True)
    }


@dataclass
class Verified:
    report: dict
    grid: MultipointQsaGrid
    cases: list
    output: object
    identity: dict


def _verified_grid(model, conditions, completed):
    points = []
    for i, condition in enumerate(conditions):
        rows = completed[i * 5 : (i + 1) * 5]
        points.append(point_from_completed_tests(
            tuple(condition[k] for k in structure.CONDITION_KEYS), rows, (r["steps"] for r in rows)))
    return MultipointQsaGrid(model, points)


def verify_build(path, report, model, conditions, library):
    grid_axes = {name: list(model.axes[name]) for name in AXIS_KEYS}
    ntests = len(conditions) * 5
    if (
        report.get("kind") != "qsa_full"
        or report.get("status") != "grid_lookup_complete"
        or report.get("gridWorkflow") is not True
        or report.get("lookupReady") is not True
        or report.get("nativeSolvedInputUsed") is not False
        or report.get("completedPatchTestCount") != patch.TOTAL
        or report.get("sourceSha256") != model.sha256
        or report.get("patchProgress", {}).get("partial") is not None
    ):
        raise ValueError(f"Expected a complete source-only finite-grid build: {path}")
    structure_path, st = bound(report["structuralResult"])
    export_path, export = bound(report["calculatedOutput"])
    cid = export["structuralIdentity"]
    policy = _experimental_policy(report, cid, st)
    if (
        st["kind"] != "qsa_grid_structure"
        or st["status"] != "grid_structure_complete"
        or st.get("nativeSolvedInputUsed") is not False
        or st["provenance"]["sourceOnly"] is not True
        or st["sourceSha256"] != model.sha256
        or st["provenance"]["sourceSha256"] != model.sha256
        or st["gridAxes"] != grid_axes
        or st["conditions"] != list(conditions)
        or st["pointCount"] != len(conditions)
        or st["currentTestIndex"] != ntests
        or len(st["completedTests"]) != ntests
        or any(
            report[k] != st[k]
            for k in (
                "sourceTgm",
                "gridAxes",
                "conditions",
                "pointCount",
                "completedTests",
                "currentTestIndex",
                "provenance",
                "structuralSteps",
                "stateDigest",
            )
        )
        or cid["structuralResultSha256"] != report["structuralResult"]["sha256"]
        or cid["structuralTests"] != ntests
        or cid["tgm_sha256"] != model.sha256
        or cid["nativeLibrarySha256"] != report["nativeLibrarySha256"]
        or cid["nativeLibrarySha256"] != st["provenance"]["nativeLibrarySha256"]
        or export.get("kind") != "qsa_grid_calculated"
        or export.get("lookupReady") is not True
        or export.get("sourceOnly") is not True
        or export.get("nativeSolvedInputUsed") is not False
        or export["axes"] != list(grid_axes.values())
        or export["completedPatchTests"] != patch.TOTAL
    ):
        raise ValueError(f"Structural source, axes, test layout or linked export differs: {path}")
    base, mass = source_controls(model)
    controls, manifest_sha = structure._read_resume(
        st["checkpointDirectory"], identity=st["provenance"], base=base, total_cases=ntests
    )
    recovery = patch.structural_recovery(st, controls)
    override = patch.patch_time_scale_override(cid)
    if patch.patch_time_scale_override(report) != override or (override is not None and not recovery):
        raise ValueError("Explicit Patch time scale differs across the bound artifacts")
    if override is None and ("patchTimeScaleFactor" in report or "patchTimeScaleFactor" in cid):
        factor = patch.structural_patch_time_scale(controls["gridTests"])
        if (not recovery or factor >= 1. or report.get("patchTimeScaleFactor") != factor
                or cid.get("patchTimeScaleFactor") != factor):
            raise ValueError("Patch time scale differs from the accepted structural time scale")
    if (
        manifest_sha != cid["structuralManifestSha256"]
        or structure.axis_limit(controls) != structure.axis_limit(st)
        or structure.axis_limit(report) != structure.axis_limit(st)
        or controls["initialized"]
        or controls["gridTests"] != st["completedTests"]
        or any(
            controls[k] != st[k]
            for k in ("structuralSteps", "calibration", "currentTestSteps", "displayCounter")
        )
    ):
        raise ValueError(f"Structural checkpoint differs: {structure_path}")
    final = patch._dynamic(Path(st["checkpointDirectory"]) / "state.json.gz")
    state_digest = {k: vectors_sha(final[k]) for k in ("positions", "velocities", "forces")}
    state_digest.update(
        ramp=final["ramp"], damping=final["damping"], adaptiveHistory=controls["adaptiveHistory"]
    )
    residual = completion_metric(final["forces"], total_mass=mass, full_state_count=len(final["positions"]))
    if (
        final.get("kind") != "dynamic_qsa_checkpoint"
        or final.get("schema_version") != 1
        or final.get("observation_mode") != "tyre_build_fresh_structure"
        or final.get("source_sha256") != model.sha256
        or final.get("settings_sha256") != controls["settingsSha256"]
        or final.get("iteration") != st["structuralSteps"]
        or state_digest != st["stateDigest"]
        or not residual.complete
        or asdict(residual) != st["latestCompletion"]
    ):
        raise ValueError("Structural terminal state does not reproduce its recorded identity or residual")
    grid = _verified_grid(model, conditions, st["completedTests"])
    source = SimpleNamespace(identity=cid, grid=grid)
    terminals, accepted = {}, {}
    selections = dict(equilibrium=0, reference=0, unattempted=0)
    cases, observations, completions = [], [], []
    links = export["patchAncestry"]
    if len(links) != patch.TOTAL:
        raise ValueError("Incomplete Patch ancestry")
    previous = None
    for ordinal, link in enumerate(links):
        case, test = divmod(ordinal, patch.TESTS_PER_CASE)
        row = patch._read_test(link["report"], source, terminal=True)
        p, entry = row[:2]
        observation_path = p.with_name("observation.json")
        observed = read(observation_path)
        done = Completed(**observed["completion"])
        if (
            entry["ordinal"] != ordinal
            or patch._link(p, entry) != link
            or entry["provenance"]["previous"] != previous
            or observed["ordinal"] != ordinal
            or observed["checkpointManifestSha256"] != link["manifestSha256"]
            or entry["observationSha256"] != digest(observation_path)
            or entry["planeOffsetM"] != observed["record"]["plane_height"]
            or done
            != Completed(
                entry["patchSteps"], entry["completion"]["combined_error"], entry["completion"]["threshold"]
            )
        ):
            raise ValueError(f"Patch observation, ordinal or predecessor differs at {ordinal}")
        if policy or "patchTimeScaleFactor" in cid:
            # Reproduce the convergence gate from the saved native forces.
            patch._terminal_positions(row, source)
        if policy:
            selected, count, actual = _continuation_steps(entry, accepted, policy=policy)
            if selected == "equilibrium":
                accepted[ordinal] = link["reportSha256"]
            terminals[p] = entry, count, actual
            selections[selected] += 1
        observations.append(SolvedPatchTest(**observed["record"]))
        completions.append(done)
        if test == patch.TESTS_PER_CASE - 1:
            cases.append(CompletedPatchCase(case, tuple(observations), tuple(completions)))
            observations, completions = [], []
        previous = link
    if report["patchProgress"]["completed"] != {"path": previous["report"], "sha256": previous["reportSha256"]}:
        raise ValueError("Final Patch progress does not match the complete chain")
    # This recomputes each case's source controls and plane sweep. The renderer
    # verifies the case forces, source conditions, thresholds, checksums and runtime table.
    short_encoder = None
    if "shortPatchConfirmation" in cid:
        from tyres.tools.tyre_build_short_confirmation import SOURCE, encoder_identity, load_encoder
        short_encoder = load_encoder(library)
        known_sources = {digest(patch.ROOT / SOURCE)}
        for generation in patch._ARCHIVE_WRITER_GENERATIONS:
            known_sources.update(generation[SOURCE])
        if (short_encoder is None or encoder_identity(short_encoder) != cid["shortPatchConfirmation"]
                or cid["sources"].get(SOURCE) not in known_sources):
            raise ValueError("Short Patch archive requires its authenticated encoder and confirmation source")
    output = grid.render(CalculatedTgmEncoder(library, archived_source=model.source, short_encoder=short_encoder), cases)
    if (
        output.deflection_step != export["midDeflectionStepM"]
        or Path(export["calculatedTgm"]).resolve() != Path(report["calculatedTgm"]).resolve()
    ):
        raise ValueError("Calculated export path or MID deflection step differs")
    for field, name, data in (
        ("calculatedTgm", "calculated.tgm", output.tgm),
        ("runtime52", "runtime52.f32le", output.runtime52_f32le),
    ):
        file = Path(report[field])
        if (
            file.resolve() != (export_path.parent / name).resolve()
            or file.read_bytes() != data
            or report[field + "Sha256"] != hashlib.sha256(data).hexdigest()
            or export["files"][name] != report[field + "Sha256"]
        ):
            raise ValueError(f"{field} did not reproduce from verified source observations: {file}")
    identity = dict(
        report=str(path),
        reportSha256=digest(path),
        source=str(model.source),
        sourceSha256=model.sha256,
        solverSha256=report["nativeLibrarySha256"],
        solverManifestSha256=cid["nativeManifestSha256"],
        structuralReportSha256=cid["structuralResultSha256"],
        structuralCheckpointSha256=manifest_sha,
        exportReportSha256=report["calculatedOutput"]["sha256"],
        calculatedTgmSha256=report["calculatedTgmSha256"],
        runtime52Sha256=report["runtime52Sha256"],
        structuralTests=ntests,
        patchTests=len(links),
        requestedMode=report.get("solveModeRequested", "reference"),
        effectiveMode=report.get("solveModeEffective", "reference"),
        structuralSteps=st["structuralSteps"],
        patchSteps=sum(c.steps for row in cases for c in row.completion),
    )
    if recovery:
        identity.update(structuralRecovery=True, axisymmetricStepLimit=structure.axis_limit(st),
                        structurallyRecoveredTests=sum("structuralTimeScaleFactor" in row for row in st["completedTests"]))
    if "patchTimeScaleFactor" in cid:
        identity["patchTimeScaleFactor"] = cid["patchTimeScaleFactor"]
    if override is not None:
        identity["patchTimeScaleOverride"] = True
    if policy:
        local_structure = structure_path == path.parent / "structure.json"
        structure_work = st["invocationSteps"] if local_structure else 0
        if type(report["invocationSteps"]) is not int or report["invocationSteps"] != structure_work:
            raise ValueError("Full report differs from the structure invocation step ledger")
        key = "patchContinuation" if policy == "continuation" else "patchEquilibrium"
        if policy == "equilibrium":
            identity.update(experimental=True, patchStartPolicy=policy)
        identity[key] = dict(
            invocation=_continuation_work(path, report, source, terminals, accepted, links, policy=policy),
            terminalSelections=selections, verifiedTerminalResiduals=len(links),
            structureInvocationSteps=structure_work, structureComputedInInvocation=local_structure,
            structuralSourcePreparation=st["provenance"].get("structuralSourcePreparation"),
            structuralEquilibrium=st["provenance"].get("structuralEquilibrium"),
        )
    return Verified(report, grid, cases, output, identity)


def rows(blob, code, width):
    return list(struct.iter_unpack(f"<{width}{code}", blob))


def compare_outputs(a, b):
    ref, new = a.output, b.output
    width = 24 + 4 * a.grid.node_count
    lookup = [rows(x.lookup_f64le, "d", width) for x in (ref, new)]
    labels = [f"header_{i}" for i in range(12)]
    labels += [f"inverse_{i // 6}_{i % 6}" for i in PACKED_INVERSE_INDICES]
    labels += [f"profile_{n}_{c}" for n in range(a.grid.node_count) for c in range(4)]
    matrices, ring = [], []
    for run in (a, b):
        all_matrices, all_ring = [], []
        for point in run.grid.points:
            observations = [RingObservation(center, rotation) for center, rotation in point.observations]
            mat = compliance_from_tests(initial_compliance(), run.grid.total_mass, *observations)["matrix"]
            all_matrices.append(tuple(x for row in mat for x in row))
            all_ring.extend((*center, *rotation) for center, rotation in point.observations)
        matrices.append(all_matrices)
        ring.append(all_ring)
    patches = []
    for i, (base, other) in enumerate(zip(a.cases, b.cases, strict=True)):
        tests = []
        for j, (x, y) in enumerate(zip(base.tests, other.tests, strict=True)):
            xyz = [[v for line in sample.solved_positions for v in line] for sample in (x, y)]
            tests.append(
                dict(
                    test=j,
                    planeHeightM=metric([x.plane_height], [y.plane_height]),
                    header=columns([x.header_first16], [y.header_first16], range(16)),
                    normalLoadN=metric([x.load_volume[0]], [y.load_volume[0]]),
                    airVolumeM3=metric([x.load_volume[1]], [y.load_volume[1]]),
                    preparedCoordinateM=metric(
                        (v for line in x.prepared_coordinate for v in line),
                        (v for line in y.prepared_coordinate for v in line),
                    ),
                    contactLoadN=metric(
                        (v for line in x.contact_loads for v in line),
                        (v for line in y.contact_loads for v in line),
                    ),
                    contactActiveMaskChanged=sum(
                        (u > 0) != (v > 0)
                        for l, r in zip(x.contact_loads, y.contact_loads, strict=True)
                        for u, v in zip(l, r, strict=True)
                    ),
                    solvedPositionM=columns(*xyz, ("x", "y", "z")),
                    referenceCompletion=asdict(base.completion[j]),
                    candidateCompletion=asdict(other.completion[j]),
                )
            )
        patch_d = [rows(q.patch_d_f32le[i], "f", 12 * 13) for q in (ref, new)]
        patches.append(
            dict(
                case=PATCH_NAMES[i],
                condition=a.grid.patch_conditions[i],
                forceXN=base.tests[0].header_first16[7],
                forceZN=base.tests[0].header_first16[8],
                planeNormal=base.tests[0].plane_normal,
                tests=tests,
                patchR=columns(
                    rows(ref.patch_r_f64le[i], "d", 16), rows(new.patch_r_f64le[i], "d", 16), range(16)
                ),
                patchD=columns(*patch_d, (f"row_{r}_sector_{s}" for r in range(12) for s in range(13)), "f"),
            )
        )
    cases = []
    for i in range(5):
        controls, axisymmetric = structural_settings(
            {"gas": {}},
            test_index=i,
            total_mass=a.grid.total_mass,
            **dict(zip(structure.CONDITION_KEYS, a.grid.points[0].condition, strict=True)),
        )
        cases.append(
            dict(
                testIndex=i,
                axisymmetric=axisymmetric,
                forceN=controls["selected_force"],
                torqueNm=controls["selected_torque"],
            )
        )
    return dict(
        structuralLoadCases=cases,
        standardProperties={
            key: metric([value], [new.standard_properties[key]])
            if isinstance(value, float)
            else columns([value], [new.standard_properties[key]], ("x", "y", "z"))
            for key, value in ref.standard_properties.items()
        },
        lookup=columns(*lookup, labels),
        compliance=columns(*matrices, (f"{r}_{c}" for r in range(6) for c in range(6))),
        ringByStructuralTest=columns(
            *ring, ("centerX", "centerY", "centerZ", "rotationX", "rotationY", "rotationZ")
        ),
        structuralCompletions=[
            dict(
                point=i,
                condition=x.condition,
                reference=[asdict(v) for v in x.completion],
                candidate=[asdict(v) for v in y.completion],
            )
            for i, (x, y) in enumerate(zip(a.grid.points, b.grid.points, strict=True))
        ],
        runtime52=columns(
            rows(ref.runtime52_f32le, "f", 52), rows(new.runtime52_f32le, "f", 52), range(52), "f"
        ),
        midDeflectionStepM=metric([ref.deflection_step], [new.deflection_step]),
        patch=patches,
    )


def compare_drive(a, b, library, suite):
    if suite is None:
        return {"status": "not_run", "reason": "No operating programmes and constructor policy supplied"}
    from tyre_test_runtime import run

    config = read(suite)
    if "sourceSha256" in config and config["sourceSha256"] != a.identity["sourceSha256"]:
        raise ValueError("Transient suite belongs to a different source TGM")
    if not config["cases"] or not isinstance(config["policy"], dict):
        raise ValueError("Transient suite requires explicit programmes and an initialization policy")
    cases, caches = [], ({}, {})
    for item in config["cases"]:
        histories = []
        for verified, cache in zip((a, b), caches, strict=True):
            opts = dict(
                backend="hybrid_c_force",
                nativeLibrary=str(library),
                calculatedPolicy=config["policy"],
                expectedCalculatedSha256=verified.identity["calculatedTgmSha256"],
            )
            history = run(
                dict(model=verified.report["calculatedTgm"], programme=item["programme"], options=opts),
                calculated_models=cache,
            )
            if history["status"] != "completed" or history["steps"] != item["programme"]["steps"]:
                raise ValueError("Incomplete transient test")
            histories.append(history)
        left, right = histories
        if left["programme"] != right["programme"] or left["dt_s"] != right["dt_s"]:
            raise ValueError("Different transient operating conditions")
        channels = {}
        for group in ("result", "hub_reaction"):
            if left[group].keys() != right[group].keys():
                raise ValueError("Transient channel inventory differs")
            for name in left[group]:
                x, y = left[group][name], right[group][name]
                if len(x) != left["steps"] or len(y) != right["steps"]:
                    raise ValueError("Incomplete transient history")
                channels[group + "." + name] = (
                    columns(x, y, ("x", "y", "z")) if isinstance(x[0], (list, tuple)) else metric(x, y)
                )
        cases.append(
            dict(
                programme=left["programme"],
                steps=left["steps"],
                sampleIntervalS=left["dt_s"],
                channels=channels,
                referenceFinalState=left["final_state"]["header_pool_sides_sha256"],
                candidateFinalState=right["final_state"]["header_pool_sides_sha256"],
            )
        )
    runtime_tables = {}
    for label, verified, cache in zip(("reference", "candidate"), (a, b), caches, strict=True):
        prepared = cache[Path(verified.report["calculatedTgm"]).resolve()]
        table = prepared.lookup_document["table"]
        encoded = b"".join(struct.pack("<52f", *row) for row in table)
        if len(encoded) != len(verified.output.runtime52_f32le):
            raise ValueError("Transient constructor did not cover the complete Runtime52 grid")
        runtime_tables[label] = dict(
            independentlyPreparedSha256=hashlib.sha256(encoded).hexdigest(),
            exportedSha256=verified.identity["runtime52Sha256"],
            byteExact=encoded == verified.output.runtime52_f32le,
            differencesByWord=columns(rows(verified.output.runtime52_f32le, "f", 52), table, range(52), "f"),
        )
    return dict(
        status="completed",
        backend="hybrid_c_force",
        initialization="experimental calculated tyre constructor",
        suite=str(suite),
        suiteSha256=digest(suite),
        policy=config["policy"],
        constructorTables=runtime_tables,
        cases=cases,
    )


def verify(reference, candidate, library, suite=None, expected_source=None):
    paths = [Path(p).resolve(strict=True) for p in (reference, candidate)]
    reports = [read(path) for path in paths]
    if reports[0].get("sourceSha256") != reports[1].get("sourceSha256"):
        raise ValueError("Different source TGM digests")
    sources = [structure.source_grid(r["sourceTgm"]) for r in reports]
    sha = sources[0][0].sha256
    if any(model.sha256 != sha or r.get("sourceSha256") != sha for (model, _), r in zip(sources, reports)):
        raise ValueError("Source TGM bytes differ from the build identity")
    if expected_source is not None and digest(expected_source) != sha:
        raise ValueError("Builds do not belong to the requested source TGM")
    library = Path(library).resolve(strict=True)
    a, b = [
        verify_build(p, r, model, conditions, library)
        for p, r, (model, conditions) in zip(paths, reports, sources, strict=True)
    ]
    return dict(
        schema=1,
        reference=a.identity,
        candidate=b.identity,
        verificationLibrary=str(library),
        verificationLibrarySha256=digest(library),
        axes=a.grid.model.axes,
        conditions=[p.condition for p in a.grid.points],
        exportedTgmByteExact=a.output.tgm == b.output.tgm,
        runtime52ByteExact=a.output.runtime52_f32le == b.output.runtime52_f32le,
        independentReexportsByteExact=True,
        physicsAcceptanceTolerance=None,
        errorScale="Each component uses the peak absolute reference value over its stated samples. A zero scale yields null.",
        differences=compare_outputs(a, b),
        transient=compare_drive(a, b, library, suite),
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for k in ("reference", "candidate", "library", "out"):
        cli.add_argument("--" + k, required=True, type=Path)
    cli.add_argument("--drive-suite", type=Path)
    cli.add_argument("--expected-source", type=Path)
    args = cli.parse_args()
    result = verify(args.reference, args.candidate, args.library, args.drive_suite, args.expected_source)
    with args.out.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2, allow_nan=False)
        file.write("\n")
    print(
        json.dumps(
            {
                k: result[k]
                for k in ("exportedTgmByteExact", "runtime52ByteExact", "independentReexportsByteExact")
            }
        )
    )
