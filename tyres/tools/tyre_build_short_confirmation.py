"""Verify early native Patch endpoints for already bound Ultra prediction candidates."""
import ctypes as ct
import math
import sys

from tyres.tools import tyre_build_timeline as trace
from tyres.tools.tyre_build_native_sidecar import load_sidecar


METHOD = "predicted_patch_20_40_v1"
SOURCE = "tyres/tools/tyre_build_short_confirmation.py"
TARGET = "rf2_qsa_short_encoder"
UNITS = ("rf2_qsa_short_encoder.c", "rf2_qsa_reduction.c", "rf2_tgm_codec.c",
         "rf2_qsa_patch_prepare.c", "rf2_lookup_prepare.c")
INCLUDES = ("rf2_qsa_calculated_output.c", "rf2_qsa_calculated_output.h", "rf2_qsa_reduction.h",
            "rf2_tgm_codec.h", "rf2_qsa_patch_prepare.h", "rf2_lookup_prepare.h")
BASES = ("cross_condition_inverse", "prefetched_independent_static")


def load_encoder(core):
    """An unsupported deployment leaves the regular 100-step controller available."""
    try:
        sidecar = load_sidecar(core, TARGET, (*UNITS, *INCLUDES))
        if sidecar is None or sidecar.dll.rf2_qsa_short_encoder_version() != 1:
            return None
        # A partial/older distribution must not produce an unrenderable checkpoint.
        from tyres.reconstruction.native_calculated_output import CalculatedTgmEncoder
        CalculatedTgmEncoder(core, short_encoder=sidecar)
        return sidecar
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def encoder_identity(sidecar):
    return dict(method=METHOD, binarySha256=sidecar.binary_sha256, manifestSha256=sidecar.manifest_sha256)


def _number(value, low, high=math.inf):
    return type(value) in (int, float) and low <= value <= min(high, sys.float_info.max)


def _digest(value):
    return isinstance(value, str) and len(value) == 64 and all(char in "0123456789abcdef" for char in value)


def _anchor(basis, diag):
    prefix = "predictionAnchor" if basis == "cross_condition_inverse" else "prefetchAnchor"
    return diag.get(prefix + "Ordinal"), diag.get(prefix + "ReportSha256")


def _stable(samples, threshold):
    values = [sample["residualN"] for sample in samples]
    ramps = [sample["ramp"] for sample in samples]
    return (len(values) == 4 and all(_number(value, 0., threshold) for value in values)
            and all(_number(ramp, 0., 1.) for ramp in ramps)
            and all(b >= a for a, b in zip(ramps, ramps[1:]))
            and values[-1] <= max(values[:-1]))


def advance(trial, session, entry, force, diag, basis):
    """Continue the same workspace to C100 if neither sampled window passes."""
    io = trial.library.fast_io
    count = trial.view.count
    total_mass = session.source.grid.total_mass
    threshold = trial.config.threshold
    samples, checks = [], []
    anchor_ordinal, anchor_sha = _anchor(basis, diag)
    evidence = dict(method=METHOD, thresholdN=threshold, samples=samples, checkedGateSteps=checks,
                    acceptedSteps=0, fallbackTo100=False, basis=basis, anchorOrdinal=anchor_ordinal,
                    anchorReportSha256=anchor_sha, staticCoefficientsSha256=diag.get("staticCoefficientsSha256"),
                    initialResidualN=diag.get("staticResidualN"))
    expected_anchor = entry.provenance["ordinal"] % 10 if basis == "cross_condition_inverse" else 0
    if (type(anchor_ordinal) is not int or anchor_ordinal != expected_anchor or not _digest(anchor_sha)
            or not _digest(evidence["staticCoefficientsSha256"]) or not _number(evidence["initialResidualN"], 0., threshold)):
        with trace.span("native.C100"):
            return trial.advance(100).completion, None
    for boundary in (20, 40):
        with trace.span(f"native.C{boundary}"):
            for _ in range(4):
                trial.advance(5)
                view = trial.view
                if (view.status[0] != trial.steps or view.status[2]
                        or int(view.history[0]) != ((entry.history.counter + trial.steps) & 0xffffffff)):
                    raise ValueError("Unexpected short-test native boundary or history counter")
                metric = io.completion(ct.string_at(view.forces, 24 * count), total_mass, count)
                if metric.threshold != threshold:
                    raise ValueError("Native and independent Patch force thresholds differ")
                samples.append(dict(step=trial.steps, residualN=metric.combined_error, ramp=view.control[0]))
            if _stable(samples[-4:], threshold):
                # The static workspace owns separate writable force and rotation buffers.
                point = force.np.ctypeslib.as_array(view.positions, shape=(3 * count,)).copy()
                refreshed = io.completion(force(point).tobytes(order="C"), total_mass, count)
                checks.append(dict(step=boundary, refreshedResidualN=refreshed.combined_error))
                if refreshed.complete:
                    evidence["acceptedSteps"] = trial.steps
                    return metric, evidence
    evidence["fallbackTo100"] = True
    with trace.span("native.C100", continued_from=trial.steps):
        return trial.advance(100 - trial.steps).completion, evidence


def validate_short_report(report):
    """Authenticate only completed, shortened tests. Ordinary partials can end at any step."""
    steps = report.get("patchSteps")
    if report.get("complete") is not True or steps not in (20, 40):
        return False
    diag = report.get("equilibrium") or {}
    p = report["provenance"]
    grid = p["grid"]
    identity = grid.get("shortPatchConfirmation") or {}
    evidence = diag.get("shortGate")
    metric = report["completion"]
    threshold = metric["threshold"]
    basis = diag.get("candidateBasis")
    anchor_ordinal, anchor_sha = _anchor(basis, diag)
    expected_anchor = report.get("test") if basis == "cross_condition_inverse" else 0
    if (type(steps) is not int or type(report["ordinal"]) is not int or report["ordinal"] < 10
            or type(p.get("initializedAdaptiveCounter")) is not int
            or not 0 <= p["initializedAdaptiveCounter"] <= 0xffffffff
            or p.get("positionBranch") != "certified_patch_equilibrium"
            or grid.get("patchStartPolicy") != "equilibrium" or identity.get("method") != METHOD
            or set(identity) != {"method", "binarySha256", "manifestSha256"}
            or not _digest(identity["binarySha256"]) or not _digest(identity["manifestSha256"])
            or not _digest(grid["sources"].get(SOURCE)) or basis not in BASES
            or diag.get("selected") != "equilibrium" or type(evidence) is not dict
            or set(evidence) != {"method", "thresholdN", "samples", "checkedGateSteps", "acceptedSteps",
                                 "fallbackTo100", "basis", "anchorOrdinal", "anchorReportSha256",
                                 "staticCoefficientsSha256", "initialResidualN"}
            or evidence["basis"] != basis or type(anchor_ordinal) is not int or anchor_ordinal != expected_anchor
            or type(evidence["anchorOrdinal"]) is not int or evidence["anchorOrdinal"] != anchor_ordinal
            or not _digest(anchor_sha) or evidence["anchorReportSha256"] != anchor_sha
            or not _digest(evidence["staticCoefficientsSha256"])
            or evidence["staticCoefficientsSha256"] != diag.get("staticCoefficientsSha256")
            or p.get("shortGateEvidence") != evidence or evidence["method"] != METHOD
            or evidence["fallbackTo100"] is not False or type(evidence["acceptedSteps"]) is not int
            or evidence["acceptedSteps"] != steps or report["invocationSteps"] != steps
            or type(diag.get("pilotSteps")) is not int or not steps <= diag["pilotSteps"] <= 60000
            or (diag["pilotSteps"] - steps) % 100 or not _number(threshold, 0.) or threshold == 0.
            or evidence["thresholdN"] != threshold or not _number(diag.get("staticResidualN"), 0., threshold)
            or evidence["initialResidualN"] != diag["staticResidualN"]
            or not _number(metric["combined_error"], 0., threshold) or diag.get("nativeResidualN") != metric["combined_error"]
            or diag.get("nativeThresholdN") != threshold
            or (p["initializedAdaptiveCounter"] + steps) & 0xffffffff != report["adaptiveHistory"]["counter"]):
        raise ValueError("Invalid short Patch test identity, history or completion")
    samples, checks = evidence["samples"], evidence["checkedGateSteps"]
    if (type(samples) is not list or len(samples) != steps // 5
            or type(checks) is not list or not 1 <= len(checks) <= steps // 20):
        raise ValueError("Invalid count of short Patch samples or refreshed-force checks")
    expected_checks = []
    for i, row in enumerate(samples, 1):
        if (type(row) is not dict or set(row) != {"step", "residualN", "ramp"}
                or type(row["step"]) is not int or row["step"] != 5 * i
                or not _number(row["residualN"], 0.) or not _number(row["ramp"], 0., 1.)):
            raise ValueError("Invalid short Patch sample")
        if i % 4 == 0 and _stable(samples[i - 4:i], threshold):
            expected_checks.append(i * 5)
    if len(expected_checks) != len(checks) or not expected_checks or expected_checks[-1] != steps:
        raise ValueError("Short Patch checks do not reproduce the observed windows")
    for boundary, check in zip(expected_checks, checks):
        if (type(check) is not dict or set(check) != {"step", "refreshedResidualN"}
                or type(check["step"]) is not int or check["step"] != boundary
                or not _number(check["refreshedResidualN"], 0.)
                or (check["refreshedResidualN"] <= threshold) != (boundary == steps)):
            raise ValueError("Invalid refreshed Patch force or chronology")
    if samples[-1]["residualN"] != metric["combined_error"]:
        raise ValueError("Short Patch final force differs from the terminal metric")
    return True
