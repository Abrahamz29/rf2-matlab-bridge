"""Compare complete regular CPU Patch states, including native refreshes and a V6 disk resume."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.native_bulk_batch import NativeBulkBatch
from tyres.reconstruction.qsa_fast_backend import FastQsaBackend
from tyres.reconstruction.qsa_patch_resident import DP, PatchWorkspaceLibrary, ResidentPatch
from tyres.tools import patch_contact_checkpoint_v6 as checkpoint
from tyres.tools.tyre_build_backend import NATIVE
from tyres.tools.verify_qsa_patch_static import source_case_arguments


def state_digest(view):
    digest = hashlib.sha256()
    for field, elements in (("positions", 3*view.count), ("velocities", 3*view.count),
                            ("forces", 3*view.count), ("contact", view.count), ("records", 230*view.cell_count)):
        digest.update(ct.string_at(getattr(view, field), elements*ct.sizeof(ct.c_double)))
    for field in ("control", "history", "metric", "status"):
        digest.update(bytes(getattr(view, field)))
    return digest.hexdigest()


def compare_steps(original, candidate, chunks):
    witnesses = {}
    for count in chunks:
        expected, actual = original.advance(count), candidate.advance(count)
        digest = state_digest(original.view)
        if expected != actual or digest != state_digest(candidate.view):
            raise AssertionError(f"Native Patch states differ at step {original.steps}")
        witnesses[original.steps] = digest
        if actual.completion is not None and actual.completion.complete:
            break
    return witnesses


def verify_standalone_getter(solver):
    """At an incomplete 100-step boundary, the separate C force must reproduce the last getter."""
    c, view = solver.config, solver.view
    if not view.status[3]:
        return None
    records = np.ctypeslib.as_array(view.records, shape=(230*view.cell_count,)).copy()
    forces = np.empty(3*view.count)
    contact = np.empty(view.count)
    reciprocals = np.empty(8)
    def pointer(data):
        return data.ctypes.data_as(DP)
    error = solver.fast.force_fn(c.N, c.L, c.S, view.positions, view.velocities, c.m, c.g,
        c.cutoff, c.edge, c.fraction, c.loads, c.cell_count, c.indices, c.reference, c.scales,
        pointer(records), c.maps, c.ends, c.links, c.anchor_targets, c.anchor_k, c.plane_k, c.normal,
        c.plane_offset, c.inner_pressure, c.outer_pressure, 0, pointer(forces), pointer(contact), pointer(reciprocals))
    for array, expected in ((forces, view.forces), (contact, view.contact), (records, view.records)):
        if error or array.tobytes() != ct.string_at(expected, array.nbytes):
            raise AssertionError("Native Patch getter differs from standalone rf2_qsa_fast.dll")
    return True


def verify(baseline, candidate, tgm, case, test, worker_counts):
    original, new = PatchWorkspaceLibrary(baseline), PatchWorkspaceLibrary(candidate)
    model, prepared, _, _, args = source_case_arguments(tgm, case, test)
    workers, standalone = {}, {}
    for count in worker_counts:
        with ResidentPatch(original, **args) as before, ResidentPatch(new, **args) as after:
            before.set_worker_count(count)
            after.set_worker_count(count)
            workers[count] = compare_steps(before, after, (1, 30, 1, 1, 66, 1, 1, 29, 30, 40))
            standalone[count] = verify_standalone_getter(after)

    provenance = dict(tgm_sha256=model.sha256, case=case, test=test, scope="regular_patch_v6_resume_check")
    with TemporaryDirectory() as temporary, ResidentPatch(original, **args) as before:
        before.set_worker_count(worker_counts[-1])
        before.advance(67)
        partial = before.materialize()
        folder = Path(temporary) / "checkpoint"
        checkpoint.save(folder, partial, provenance=provenance)
        state, contact, history, steps = checkpoint.load(folder, prepared.state, expected_provenance=provenance)
        if (state, contact, history, steps) != (partial.state, partial.contact, partial.history, 67):
            raise AssertionError("V6 disk resume differs from original state")
        bulk = NativeBulkBatch(NATIVE / "rf2_bulk_batch.dll")
        fast = FastQsaBackend(NATIVE / "rf2_qsa_fast.dll", state=state,
                              assembly_inputs={**prepared.assembly_inputs, "bulk_batch_kernel": bulk})
        restored = dict(args, fast=fast, state=state, contact=contact, history=history, steps=steps)
        with ResidentPatch(new, **restored) as after:
            after.set_worker_count(worker_counts[-1])
            resume = compare_steps(before, after, (28, 1, 3, 1, 1, 27, 64, 7))
    return dict(tgm=str(tgm), sourceSha256=model.sha256, case=case, test=test,
                baselineSha256=original.binary_sha256, candidateSha256=new.binary_sha256,
                byWorkerCount=workers, standaloneGetterBitEqual=standalone,
                standaloneFastSha256=args["fast"].build_report["output_sha256"],
                diskResumeSteps=67, resumedAtWorkerCount=worker_counts[-1], resume=resume)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for arg in ("baseline", "candidate", "tgm"):
        cli.add_argument("--"+arg, required=True, type=Path)
    cli.add_argument("--case", type=int, default=7)
    cli.add_argument("--test", type=int, default=1)
    cli.add_argument("--workers", type=int, nargs="+", default=[1, 2, 4, 6, 8])
    cli.add_argument("--out", type=Path)
    args = cli.parse_args()
    result = verify(args.baseline, args.candidate, args.tgm, args.case, args.test, args.workers)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(result))
