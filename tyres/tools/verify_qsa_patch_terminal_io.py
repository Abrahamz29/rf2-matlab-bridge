"""Verify an actual native Patch handoff, the V6 reader and a second TGM observer."""
import argparse
from array import array
import ctypes as ct
from dataclasses import asdict, replace
import gzip
import hashlib
import itertools
import json
from pathlib import Path
import re
import struct
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.qsa_geometry import geometry_from_tgm
from tyres.reconstruction.qsa_air_volume import air_volume
from tyres.reconstruction.qsa_convergence import completion_metric, native_total_mass
from tyres.reconstruction.qsa_native_crt_trig import sin_cos
from tyres.reconstruction.qsa_observers import ring_rotation
from tyres.reconstruction.qsa_patch_source_setup import _section_count_from_tgm
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools import patch_contact_checkpoint_v6 as v6, tyre_build_patch_terminal as terminal
from tyres.tools import tyre_build_grid_patch as runner
from tyres.tools.tyre_build_grid_patch_resident import ResidentGridPatch


def check_reductions(io, positions, forces, masses, inner_x, sections, layers, rim_volume):
    """Compare the exported full-mesh reductions with the reference word for word."""
    count = len(positions)
    points = array("d", itertools.chain.from_iterable(positions))
    xs = array("d", inner_x)
    volume = ct.c_double()
    status = io.dll.rf2_qsa_patch_air_volume(points.buffer_info()[0], count, len(xs), layers,
        sections, xs.buffer_info()[0], rim_volume, ct.byref(volume))
    reference = air_volume(positions, xs, section_count=sections, layer_count=layers, rim_volume=rim_volume)
    assert status == 0 and struct.pack("<d", volume.value) == struct.pack("<d", reference.volume)
    force_bytes = array("d", itertools.chain.from_iterable(forces)).tobytes()
    mass = native_total_mass(masses)
    actual = asdict(io.completion(force_bytes, mass, count))
    expected = asdict(completion_metric(forces, total_mass=mass, full_state_count=count))
    assert actual.keys() == expected.keys()
    for key in expected:
        if type(expected[key]) is float:
            assert struct.pack("<d", actual[key]) == struct.pack("<d", expected[key])
        else:
            assert actual[key] == expected[key]


def verify_regular(structure, library, previous, reference_terminal, out):
    """Run a real regular case, uninterrupted and through a fresh V6 restore."""
    out.mkdir(parents=True, exist_ok=False)
    original = json.loads(reference_terminal.read_bytes())
    steps = original["patchSteps"]
    if not original["complete"] or steps <= 100:
        raise ValueError("A completed regular reference case with multiple blocks is required")
    args = dict(structural_result=structure, library=library, workers=4, max_seconds=300.)
    saved = []
    writer = terminal.FastPatchIO.save

    def checked_save(io, folder, progress, provenance):
        assert isinstance(progress.state, terminal.ConfirmedState)
        saved.append(progress.steps)
        return writer(io, folder, progress, provenance)

    with patch.object(terminal.FastPatchIO, "save", checked_save):
        direct = runner.run_grid_patch(**args, previous_report=previous, out=out / "direct", max_steps=steps)
        partial = runner.run_grid_patch(**args, previous_report=previous, out=out / "partial", max_steps=steps - 50)
        assert not partial["complete"] and partial["patchSteps"] == steps - 50
        resumed = runner.run_grid_patch(**args, resume=out / "partial/result.json", out=out / "resumed", max_steps=50)
    assert saved == [steps, steps]
    reference_folder = Path(original["stateCheckpoint"])
    reference_state = gzip.decompress((reference_folder / "state.json.gz").read_bytes())
    reference_control = (reference_folder / "control.json").read_bytes()
    reference_observation = json.loads(reference_terminal.with_name("observation.json").read_bytes())
    old_binding = v6._settings_sha(original["provenance"]).encode()
    assert reference_state.count(old_binding) == 1
    for folder, report in ((out / "direct", direct), (out / "resumed", resumed)):
        state = Path(report["stateCheckpoint"])
        # V6 authenticates the implementation through the complete provenance digest.
        # Compare every byte, allowing only the required new source binding.
        new_binding = v6._settings_sha(report["provenance"]).encode()
        assert gzip.decompress((state / "state.json.gz").read_bytes()) == reference_state.replace(old_binding, new_binding)
        assert (state / "control.json").read_bytes() == reference_control
        observation = json.loads((folder / "observation.json").read_bytes())
        assert all(observation[key] == reference_observation[key] for key in ("record", "completion"))
        assert all(report[key] == original[key] for key in ("ordinal", "patchSteps", "completion", "totalGetterCalls"))
        assert "equilibrium" not in report and "fastPatchIo" in report["provenance"]["grid"]
    assert direct["provenance"] == resumed["provenance"]
    assert direct["checkpointManifestSha256"] == resumed["checkpointManifestSha256"]
    return dict(ordinal=original["ordinal"], completedRegularSteps=steps, splitAfter=partial["patchSteps"],
                resumedNativeSteps=resumed["invocationSteps"], originalStateSha256=hashlib.sha256(reference_state).hexdigest(),
                stateBytesEqualWithAuthenticatedProvenance=True, controlBytesEqual=True, observationsEqual=True,
                directAndResumedManifestSha256=direct["checkpointManifestSha256"], getterCalls=direct["totalGetterCalls"],
                io=direct["provenance"]["grid"]["fastPatchIo"])


def verify(structure, library, other_tgm, other_state, out):
    out.mkdir(parents=True, exist_ok=False)
    original_progress = terminal.confirmed_progress
    expected = []

    def capture(trial):
        actual = original_progress(trial)
        if not isinstance(actual.state, terminal.ConfirmedState):
            raise AssertionError("Expected the optional verified I/O library")
        # Both exports read the same physical end of the actual 100-step pilot.
        if not trial.refreshes:
            data = trial.fast.packed.records
            ct.memmove(data, trial.view.records, ct.sizeof(data))
            trial.state = replace(trial.state, bulk_groups=trial.fast._groups(trial.state.bulk_groups, True))
        expected.append(trial.materialize(stopped="converged_block"))
        return actual

    def compare_observer(*args, **kwargs):
        actual = observe(*args, **kwargs)
        baseline = observe(*args, **{k: v for k, v in kwargs.items() if k != "summary_fn"})
        if tuple(map(asdict, actual)) != tuple(map(asdict, baseline)):
            raise AssertionError("Native Patch observation differs")
        # Source overrides may turn either fixed-force axis completely off.
        # Exercise the observer/checkpoint boundary with an explicit zero TGM.
        model, prepared, settings, sweep, state, controls, report = args
        source = Path(model.source).read_text(encoding="utf-8-sig")
        source = re.sub(r"(?m)^[ \t]*(?:LateralTestForce|LongitudinalTestForce)\s*=.*$", "", source)
        path = out / "explicit-zero-patch-forces.tgm"
        path.write_text(source.replace("[QuasiStaticAnalysis]", "[QuasiStaticAnalysis]\n"
                                      "LateralTestForce=0\nLongitudinalTestForce=0", 1), encoding="utf-8")
        zero = load_tgm(path).require_valid()
        for case in range(7, 11):
            update = dict(report, case=case)
            row, _ = observe(zero, prepared, dict(settings, patch_force=(0., 0.)), sweep,
                             dict(state, patch_force=(0., 0.)), controls, update, **kwargs)
            if row.header_first16[7:9] != (0., 0.):
                raise AssertionError("Explicit zero force was replaced")
        try:
            observe(zero, prepared, dict(settings, patch_force=(1., 0.)), sweep, dict(state, patch_force=(1., 0.)),
                    controls, dict(report, case=8), **kwargs)
        except ValueError as exc:
            if "source-derived" not in str(exc):
                raise
        else:
            raise AssertionError("An unrequested tangential force was admitted")
        return actual

    observe = runner.observe
    with ResidentGridPatch(structure, library, start_policy="equilibrium", workers=6) as session:
        with patch.object(terminal, "confirmed_progress", capture), patch.object(runner, "observe", compare_observer):
            report = runner.run_grid_patch(structural_result=structure, library=library, session=session,
                                          out=out / "patch", max_steps=100, max_seconds=60.)
        if not report["complete"] or report["patchSteps"] != 100 or len(expected) != 1:
            raise AssertionError("Native pilot was not confirmed: " + str(report.get("equilibrium")))
        if session.terminal(out / "patch/result.json").state["positions"] != expected[0].state.positions:
            raise AssertionError("Successor coordinates differ")
        io = session.source.workspace.fast_io
        angles = session.source.angles
    reference = out / "reference"
    v6.save(reference, expected[0], provenance=report["provenance"])
    folder = Path(report["stateCheckpoint"])
    raw = gzip.decompress((folder / "state.json.gz").read_bytes())
    if (raw != gzip.decompress((reference / "state.json.gz").read_bytes()) or
            (folder / "control.json").read_bytes() != (reference / "control.json").read_bytes()):
        raise AssertionError("V6 state or controller differs")
    restored = v6.load(folder, expected[0].state, expected_provenance=report["provenance"])
    if restored != (expected[0].state, expected[0].contact, expected[0].history, expected[0].steps):
        raise AssertionError("Existing V6 reader reconstructed a different state")

    # This independent observer replay accepts a real source-bound dynamic
    # checkpoint. Its iteration may belong to a structural test.
    model = load_tgm(other_tgm).require_valid()
    state = json.loads(gzip.decompress(other_state.read_bytes()))
    if state["source_sha256"] != model.sha256:
        raise ValueError("Second checkpoint does not belong to the supplied TGM")
    geometry = geometry_from_tgm(model)
    sections = _section_count_from_tgm(model)
    count = len(state["positions"])
    layers, remainder = divmod(count, sections * len(geometry))
    if remainder or not layers:
        raise ValueError("Invalid secondary mesh dimensions")
    factors = tuple(_field(node, "RingAndRim")[0] for node in model.nodes)
    inputs = (state["positions"], state["masses"], factors,
              tuple(g.inner for g in geometry), tuple(g.outer for g in geometry))
    args = dict(section_count=sections, layer_count=layers,
                atan2_fn=lambda y, x: runner.atan2_observed(y, x, angles), sin_cos_fn=sin_cos)
    actual = io.ring_rotation(*inputs, **args).rotation
    baseline = ring_rotation(*inputs, **args).rotation
    if struct.pack("<3d", *actual) != struct.pack("<3d", *baseline):
        raise AssertionError("Secondary TGM ring rotation differs")
    if io.has_reductions:
        rim = next(float(field.raw_value) for section in model.sections if section.name == "QuasiStaticAnalysis"
                   for field in section.assignments if field.key == "RimVolume")
        check_reductions(io, state["positions"], state["forces"], state["masses"], (g.inner[0] for g in geometry),
                         sections, layers, rim)
    secondary_rotation_count = 0
    for group in state["bulk_rotations"]:
        if not group:
            continue
        records = [r for cell in group for r in cell]
        data = array("d", itertools.chain.from_iterable(records)).tobytes()
        shape = (len(group), len(group[0]), len(records[0]))
        encoded = io._array_member(data, 0, shape)
        if gzip.decompress(encoded) != json.dumps(group, separators=(",", ":"), allow_nan=False).encode():
            raise AssertionError("Secondary TGM rotations differ in the V6 serialization")
        secondary_rotation_count += len(records)
    return dict(completeNativeSteps=report["patchSteps"], sourceSha256=report["provenance"]["tgm_sha256"],
        stateSha256=hashlib.sha256(raw).hexdigest(), controlBytesEqual=True, fullV6RestoreEqual=True,
        observationEqual=True, secondarySource=model.sha256, secondarySections=sections, secondaryLayers=layers,
        secondaryProfileNodes=len(geometry), secondaryStateCount=count, secondaryRingRotation=actual,
        secondaryRingWordsEqual=True, secondaryV6RotationCount=secondary_rotation_count,
        secondaryV6RotationJsonBytesEqual=True, secondaryNativeReductionsChecked=io.has_reductions,
        explicitZeroForceObserverCases=[7, 8, 9, 10], io=io.identity)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("structural-result", "native-library", "out"):
        cli.add_argument("--" + arg, required=True, type=Path)
    for arg in ("other-tgm", "other-state", "regular-previous", "regular-terminal"):
        cli.add_argument("--" + arg, type=Path)
    args = cli.parse_args()
    if args.regular_terminal and args.regular_previous and not (args.other_tgm or args.other_state):
        verified = verify_regular(args.structural_result, args.native_library, args.regular_previous,
                                  args.regular_terminal, args.out)
    elif args.other_tgm and args.other_state and not (args.regular_previous or args.regular_terminal):
        verified = verify(args.structural_result, args.native_library, args.other_tgm, args.other_state, args.out)
    else:
        cli.error("Supply either the prior and terminal regular report, or the second source TGM and state")
    (args.out / "checked.json").write_text(json.dumps(verified, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(verified))
