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
    if (
        manifest_sha != cid["structuralManifestSha256"]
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
    points = []
    for i, condition in enumerate(conditions):
        rows = st["completedTests"][i * 5 : (i + 1) * 5]
        points.append(
            point_from_completed_tests(
                tuple(condition[k] for k in structure.CONDITION_KEYS), rows, (r["steps"] for r in rows)
            )
        )
    grid = MultipointQsaGrid(model, points)
    source = SimpleNamespace(identity=cid, grid=grid)
    cases, observations, completions = [], [], []
    links = export["patchAncestry"]
    if len(links) != patch.TOTAL:
        raise ValueError("Incomplete Patch ancestry")
    previous = None
    for ordinal, link in enumerate(links):
        case, test = divmod(ordinal, patch.TESTS_PER_CASE)
        p, entry, _, _ = patch._read_test(link["report"], source, terminal=True)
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
    output = grid.render(CalculatedTgmEncoder(library, archived_source=model.source), cases)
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
