"""Bounded real-grid parity for the additive resident preparation/cache helper."""
from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tyres.tools import tyre_build_grid_patch as old
from tyres.tools.tyre_build_grid_patch_resident import ResidentGridPatch
from tyres.reconstruction.qsa_fast_backend import _array, _vectors


def payload(progress):
    return tuple(bytes(_vectors(getattr(progress.state, field))) for field in
                 ("positions", "velocities", "forces")) + (bytes(_array(progress.contact)),)


def verify(args):
    args.out.mkdir(parents=True, exist_ok=False)
    started = perf_counter()
    with ResidentGridPatch(args.structure, args.library) as ctx:
        rows = []
        for path in (args.previous0, args.previous1):
            previous = old._read_test(path, ctx.source, terminal=True)
            reference = old._prepare_contact(ctx.source, previous)
            prepared = ctx.prepare(previous_report=path)
            candidate = (prepared.prepared, prepared.settings, prepared.sweep, prepared.state,
                         prepared.history, prepared.provenance, prepared.position_proof)
            assert candidate == reference
            assert bytes(_vectors(prepared.state.positions)) == bytes(_vectors(reference[3].positions))
            rows.append(dict(ordinal=prepared.provenance["ordinal"],
                             provenance_exact=True, prepared_state_exact=True,
                             position_sha256=prepared.provenance["selectedPositionsSha256"]))
        assert ctx.stats["terminal_decodes"] == 2
        retained = ctx.terminal(args.previous1)
        try:
            retained.state["positions"][0][0] = 0.
        except TypeError:
            pass
        else:
            raise AssertionError("Terminal snapshot was mutable")
        prepare_seconds = perf_counter() - started

        # Compare one uninterrupted 100-step call with a retained 99+1 split.
        inputs = {**prepared.prepared.assembly_inputs,
                  "bulk_batch_kernel": old.NativeBulkBatch(old.NATIVE / "rf2_bulk_batch.dll")}
        fast = old.FastQsaBackend(old.NATIVE / "rf2_qsa_fast.dll", state=prepared.state,
                                  assembly_inputs=inputs)
        reference = old.advance_prepared_resident(ctx.source.workspace, fast=fast,
            state=prepared.state, contact=prepared.contact, history=prepared.history, steps=0,
            gas=prepared.prepared.gas, step_factor=prepared.settings["step_factor"],
            time_scale_s=prepared.settings["time_scale_s"], goal_load_n=prepared.settings["goal_load_n"],
            max_steps=100, max_seconds=120.)
        ctx.open_test(prepared)
        first = ctx.advance(max_steps=99)
        checkpoint = args.out / "split99" / "state.checkpoint"
        checkpoint.parent.mkdir()
        old.save(checkpoint, first, provenance=prepared.provenance)
        report = dict(kind=old.KIND, provenance=prepared.provenance,
            ordinal=prepared.provenance["ordinal"], case=0, test=2, sourceOnly=True,
            nativeSolvedInputUsed=False, complete=False, stopped=first.stopped,
            stateCheckpoint=str(checkpoint.resolve()),
            checkpointManifestSha256=old.sha(checkpoint / "manifest.json"),
            patchSteps=first.steps, adaptiveHistory=asdict(first.history),
            totalGetterCalls=ctx.total_getter_calls)
        report_path = checkpoint.parent / "result.json"
        report_path.write_text(json.dumps(report, allow_nan=False), encoding="utf-8")
        second = ctx.advance(max_steps=1)
        assert replace(second, getter_calls=first.getter_calls + second.getter_calls) == reference
        assert payload(second) == payload(reference)
        assert bytes(ctx._resident.fast.packed.records) == bytes(fast.packed.records)
        assert ctx.stats["native_creates"] == 1 and ctx.stats["native_advances"] == 2
        stats = dict(ctx.stats)
        ctx.close_test()

    # A fresh context must re-admit the structural grid and the immutable V6
    # checkpoint. It cannot consume the old process-local terminal cache.
    with ResidentGridPatch(args.structure, args.library) as restarted:
        resumed = restarted.prepare(resume=report_path)
        assert resumed.provenance == prepared.provenance and resumed.steps == 99
        restarted.open_test(resumed)
        final = restarted.advance(max_steps=1)
        assert replace(final, getter_calls=first.getter_calls + final.getter_calls) == reference
        assert payload(final) == payload(reference)
        assert bytes(restarted._resident.fast.packed.records) == bytes(fast.packed.records)
        assert restarted.stats["structural_admissions"] == 1
        assert restarted.stats["terminal_decodes"] == 2

    # Only mutate an ignored copy of the report; original checkpoint stays read-only.
    copy = args.out / "terminal-copy.json"
    copy.write_bytes(args.previous1.read_bytes())
    with ResidentGridPatch(args.structure, args.library) as guard:
        guard.terminal(copy)
        copy.write_bytes(copy.read_bytes() + b"\n")
        try:
            guard.terminal(copy)
        except ValueError as exc:
            assert "changed" in str(exc)
        else:
            raise AssertionError("Mutated cached terminal was accepted")
    result = dict(all_exact=True, fixture_structure=str(args.structure.resolve()),
        fixture_structure_sha256=old.sha(args.structure), library_sha256=old.sha(args.library),
        helper_sha256=old.sha(ROOT / "tyres/tools/tyre_build_grid_patch_resident.py"),
        preparations=rows, cache_stats=stats, preparation_comparison_seconds=prepare_seconds,
        total_seconds=perf_counter() - started, compared_steps=100,
        split=[99, 1], fresh_context_resume_exact=True, checkpoint_mutation_rejected=True,
        scope="Real retained multipoint states; one fresh 100-step successor, no full new sweep",
        native_cross_test_arena_reuse=False)
    (args.out / "verification.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--structure", type=Path, required=True)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--previous0", type=Path, required=True)
    parser.add_argument("--previous1", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    verify(parser.parse_args())
