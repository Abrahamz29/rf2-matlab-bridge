"""Compare the optional static residual with the ordinary C force on a supplied TGM."""
import argparse
from contextlib import ExitStack
import ctypes as ct
import hashlib
import json
import math
from pathlib import Path
import sys
from time import monotonic
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

import numpy as np
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.qsa_air_volume import air_volume
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_multipoint import PLANE_NORMAL
from tyres.reconstruction.qsa_patch_preparation_cache import PatchPreparationCache
from tyres.reconstruction.qsa_patch_resident import PatchWorkspaceLibrary, ResidentPatch
from tyres.reconstruction.qsa_volume import sum_contact_normal_force
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.tgm_container_schema import compact_legacy, native_bytes
from tyres.tools.tgm_lookup_extract import decode_lookup_data, decode_lookup_v2, parse_sections
from tyres.tools.tyre_build_backend import NATIVE, source_controls
from tyres.tools.tyre_build_patch_equilibrium import (
    _bind_static, _coefficient_digest, _MeshGraph, _Rejected, _StaticForces, PatchEquilibriumSolver,
)


class ProbeSession(SimpleNamespace):
    """Owns the independently prepared source arguments during this kernel check."""


def compare_terminal(resident, candidate, prepared, seconds):
    """Compare converged states after separately running the original integration."""
    started = monotonic()
    while resident.steps < 60000 and monotonic() - started < seconds:
        metric = resident.advance(100).completion
        if metric.complete:
            break
    result = dict(steps=resident.steps, elapsedSeconds=monotonic()-started,
                  referenceConverged=metric.complete, referenceResidualN=metric.combined_error)
    if not metric.complete or candidate is None:
        return result
    view = resident.view
    reference = np.ctypeslib.as_array(view.positions, shape=(3*view.count,)).reshape(-1, 3)
    contact = np.ctypeslib.as_array(view.contact, shape=(view.count,))
    coordinates = np.asarray(candidate.state.positions)
    candidate_contact = np.asarray(candidate.contact)
    normal = np.asarray(prepared.assembly_inputs["plane_normal"])

    def quantities(x, f):
        volume = air_volume(x, tuple(p[0] for p in prepared.assembly_inputs["inner_geometry"]),
            section_count=resident.config.S, layer_count=resident.config.L, rim_volume=prepared.gas.rim_volume)
        moment = np.cross(x, f[:, None]*normal).sum(axis=0)
        return dict(normalForceN=sum_contact_normal_force(f), volumeM3=volume.volume,
                    contactMomentAboutOriginNm=moment.tolist(), loadedNodes=int(np.count_nonzero(f)))

    r, a = quantities(reference, contact), quantities(coordinates, candidate_contact)
    result.update(reference=r, equilibrium=a, comparedTerminals=True,
        changedContactNodes=int(np.count_nonzero((candidate_contact > 0) != (contact > 0))),
        maximumNodeDisplacementM=float(np.linalg.norm(reference-coordinates, axis=1).max()),
        maximumNodeContactDifferenceN=float(np.abs(contact-candidate_contact).max()),
        normalForceDifferenceN=a["normalForceN"]-r["normalForceN"],
        volumeDifferenceM3=a["volumeM3"]-r["volumeM3"],
        normalForceDifferenceFraction=(a["normalForceN"]/r["normalForceN"]-1.) if r["normalForceN"] else None,
        volumeDifferenceFraction=a["volumeM3"]/r["volumeM3"]-1.)
    return result


def source_case_arguments(tgm, case, test):
    """Construct independent-test inputs from a supplied TGM with solved profiles."""
    model = load_tgm(tgm).require_valid()
    sections = parse_sections(tgm.read_text(encoding="utf-8-sig"))
    expected = math.prod(len(model.axes[k]) for k in ("GaugePressure", "CarcassTemperature", "RotationSquared"))
    if "LookupV2" in sections:
        payload = native_bytes(decode_lookup_v2(sections["LookupV2"])["payload"])
    else:
        legacy = decode_lookup_data(sections["LookupData"])
        payload = compact_legacy(native_bytes(legacy["payload"]), len(model.nodes), expected, float(legacy["version"]))
    records = np.frombuffer(payload, dtype="<f8").reshape(-1, 24 + 4*len(model.nodes))
    if len(records) != expected:
        raise ValueError("Lookup grid differs from the TGM axes")
    base, _ = source_controls(model)
    prepared, settings, _ = PatchPreparationCache(model, records).prepare(
        base, case=case, test=test, normal=PLANE_NORMAL)
    bulk = NativeBulkBatch(NATIVE / "rf2_bulk_batch.dll")
    fast = FastQsaBackend(NATIVE / "rf2_qsa_fast.dll", state=prepared.state,
                          assembly_inputs={**prepared.assembly_inputs, "bulk_batch_kernel": bulk})
    args = dict(fast=fast, state=prepared.state, contact=prepared.plane_magnitudes, steps=0,
        history=AdaptiveHistory(0, 0., 0., 0., 0), gas=prepared.gas,
        step_factor=settings["step_factor"], time_scale_s=settings["time_scale_s"], goal_load_n=settings["goal_load_n"])
    return model, prepared, settings, bulk, args


def verify(library, tgm, case, test, workers, try_equilibrium=False, reference_seconds=0.):
    """This checks native kernel parity using the supplied file's solved grid."""
    model, prepared, settings, bulk, args = source_case_arguments(tgm, case, test)
    fast = args["fast"]
    core = PatchWorkspaceLibrary(library)
    session = ProbeSession(source=SimpleNamespace(workspace=core), workers=workers,
                           native_arguments=lambda entry: (bulk, args))
    entry = SimpleNamespace(prepared=prepared, state=prepared.state, steps=0, resumed_manifest_sha256=None,
                            position_proof={}, provenance={"ordinal": 0, "previous": None})
    digest = lambda a: hashlib.sha256(a.tobytes()).hexdigest()
    deadline = monotonic() + 60.
    with ExitStack() as stack:
        _, _, accelerated = _bind_static(session, entry, np, {"forceCalls": 0}, deadline, stack)
        if accelerated.static is None:
            raise ValueError("A fingerprinted static sidecar is required for this comparison")
        # This handle is used for the ordinary 100-step comparison after static probes.
        original = stack.enter_context(ResidentPatch(core, **args))
        raw = _StaticForces(np, original.config, fast, prepared.state.positions, {"forceCalls": 0}, deadline, core)
        c = accelerated.config
        indices = np.ctypeslib.as_array(c.indices, shape=(8*c.cell_count,))
        _MeshGraph.verify_topology(np, c, indices)
        broken = indices.copy().reshape(-1, 8)
        broken[0, 0] = broken[0, 1]
        try:
            _MeshGraph.verify_topology(np, c, broken)
        except _Rejected:
            pass
        else:
            raise AssertionError("Corrupt cell incidence accepted")
        base_digest = _coefficient_digest(accelerated)
        unloaded_digest = _coefficient_digest(accelerated, strip_tangential_load=True)
        changed = []
        for field in ("plane_offset", "inner_pressure"):
            previous = getattr(c, field)
            setattr(c, field, math.nextafter(previous, math.inf))
            different = _coefficient_digest(accelerated)
            assert _coefficient_digest(accelerated, strip_tangential_load=True) != unloaded_digest
            setattr(c, field, previous)
            assert different != base_digest
            changed.append(field)
        previous_load, edge, fraction = c.loads[2], c.edge, c.fraction
        c.loads[2] += 1.
        c.edge, c.fraction = edge + 1, math.nextafter(fraction, math.inf)
        assert _coefficient_digest(accelerated) != base_digest
        assert _coefficient_digest(accelerated, strip_tangential_load=True) == unloaded_digest
        c.loads[2], c.edge, c.fraction = previous_load, edge, fraction
        coef = accelerated.records.reshape(-1, 23)
        previous = coef[0, 13]
        coef[0, 13] = math.nextafter(previous, math.inf)
        assert _coefficient_digest(accelerated) != base_digest
        coef[0, 13] = previous
        assert _coefficient_digest(accelerated) == base_digest
        fields = {}
        for i in range(2):
            coordinates = accelerated.start.copy()
            coordinates[::71] += i*1.e-7
            reference = raw(coordinates)
            actual = accelerated(coordinates)
            for name, a, b in (("force", reference, actual), ("contact", raw.contact, accelerated.contact),
                               ("rotationsAndMaterial", raw.records, accelerated.records)):
                assert a.tobytes() == b.tobytes(), (tgm.name, case, test, name)
                fields[name] = digest(a)
        lib = accelerated.static.library.dll
        handle, view = accelerated.static.handle, accelerated.static.view
        assert lib.rf2_patch_static_force(handle, fast.count - 1, raw.start.ctypes.data_as(type(view.positions)), c.loads)
        assert lib.rf2_patch_static_force(handle, fast.count, view.positions, c.loads)
        original.set_worker_count(workers)
        first = original.advance(100).completion
        dynamic = lambda view: tuple(ct.string_at(p, n*8) for p, n in (
            (view.positions, 3*view.count), (view.velocities, 3*view.count), (view.forces, 3*view.count),
            (view.contact, view.count), (view.records, 230*view.cell_count)))
        first_state = dynamic(original.view)
        with ResidentPatch(core, **args) as repeat:
            repeat.set_worker_count(workers)
            second = repeat.advance(100).completion
            assert first == second and first_state == dynamic(repeat.view)
        result = dict(tgm=str(tgm), sourceSha256=model.sha256, sections=c.S, layers=c.L, profileNodes=c.N,
                    case=case, test=test, workers=workers, prescribedForceN=list(c.loads[2:4]),
                    fixedPressurePa=c.inner_pressure, ambientPressurePa=c.outer_pressure, angularSpeedRadS=c.loads[0],
                    planeOffsetM=c.plane_offset, temperatureK=settings["carcass_temperature_k"],
                    timestepS=c.time_scale, stepFactor=c.step_factor,
                    cells=c.cell_count, staticResidualComparisons=2, exactFinalProbesSha256=fields,
                    independentOrdinarySteps=100, ordinaryCombinedResidualN=first.combined_error,
                    ordinaryStateAndCompletionBitEqual=True, invalidNodeCountAndAliasRejected=True,
                    corruptTopologyRejected=True, distinctEquationKeys=changed+["patchForce", "material"],
                    staticDllSha256=accelerated.static.library.binary_sha256,
                    scope="Real source and supplied solved profile; kernel and isolation comparison, not a full build")
    if try_equilibrium or reference_seconds:
        # Freeze the independent reference rotations, positions, forces and history
        # before the candidate's legacy materializer can populate its Python packing.
        with ResidentPatch(core, **args) as reference:
            reference.set_worker_count(workers)
            attempt = PatchEquilibriumSolver(include_tangential=True).try_candidate(
                session, entry, max_seconds=15., max_steps=100)
            if attempt.progress is not None:
                assert attempt.progress.steps == 100 and attempt.progress.completion.complete
            result["standaloneEquilibriumTrial"] = attempt.diagnostics
            if reference_seconds:
                result["pairedOrdinaryReference"] = compare_terminal(reference, attempt.progress, prepared, reference_seconds)
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--dll", type=Path, required=True)
    cli.add_argument("--tgm", type=Path, required=True)
    cli.add_argument("--case", type=int, default=7)
    cli.add_argument("--test", type=int, default=1)
    cli.add_argument("--workers", type=int, default=1)
    cli.add_argument("--try-equilibrium", action="store_true")
    cli.add_argument("--reference-seconds", type=float, default=0.)
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    if not math.isfinite(args.reference_seconds) or args.reference_seconds < 0:
        cli.error("--reference-seconds must be finite and nonnegative")
    result = verify(args.dll, args.tgm, args.case, args.test, args.workers, args.try_equilibrium, args.reference_seconds)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))
