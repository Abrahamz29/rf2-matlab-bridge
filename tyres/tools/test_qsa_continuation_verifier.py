"""Check continuation accounting; optionally audit a real bounded Patch phase."""
import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch as mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.tools import verify_qsa_full_pair as verify


def segment(steps=100, invocation=100, resumed=None, selected=None, pilot=0, complete=True):
    branch = "certified_patch_equilibrium" if selected == "equilibrium" else "fresh_test0"
    item = dict(ordinal=0, case=0, test=0, patchSteps=steps, invocationSteps=invocation,
                resumedFromManifestSha256=resumed, complete=complete,
                status="patch_test_complete" if complete else "bounded_partial", checkpointManifestSha256="b" * 64,
                nativeWorkSteps=pilot if selected == "equilibrium" else invocation + pilot,
                provenance=dict(positionBranch=branch, previous=None, selectedPositionsSha256="a" * 64,
                                grid=dict(structuralTests=40, patchSolverLibraries=dict(numpy="2", scipy="1"))),
                positionSelection=dict(branch=branch, selected_sha256="a" * 64, case=0, test=0,
                                       structural_test_count=40, requested_auto_id=40),
                completion=dict(combined_error=0.01, threshold=0.02))
    if selected is not None:
        item["equilibrium"] = dict(method="fixed_control_patch_continuation_v1", selected=selected,
                                   pilotSteps=pilot, nativeResidualN=0.01, nativeThresholdN=0.02,
                                   numpyVersion="2", scipyVersion="1")
    return item


class ContinuationVerifier(unittest.TestCase):
    def test_ultra_fast_mode_fallback_and_historical_exports(self):
        modules = ("equilibrium", "static", "reuse")
        identity = dict(patchStartPolicy="equilibrium", patchSolverLibraries=dict(numpy="2", scipy="1"),
                        sources={f"tyres/tools/tyre_build_patch_{m}.py": "c"*64 for m in modules})
        solver = dict(method="banded_and_fourier_newton_with_native_confirmation", solverSha256="a"*64,
                      axisGateSteps=1000, fullGateSteps=100)
        stats = dict(identity=solver, accepted=40, fallback=0)
        st = dict(engine="native_verified_equilibrium_structure", structuralEquilibrium=stats,
                  provenance=dict(structuralEquilibrium=solver))
        report = dict(solveModeRequested="ultra_fast", solveModeEffective="ultra_fast", experimental=True,
                      patchStartPolicy="equilibrium", structuralEquilibrium=stats)
        self.assertEqual(verify._experimental_policy(report, identity, st), "equilibrium")
        for r, cid, structure in (
                (dict(report, solveModeRequested="fast"), identity, st),
                (dict(report, solveModeEffective="fast"), identity, st),
                (dict(report, experimental=1), identity, st),
                (dict(report, patchStartPolicy="reference"), identity, st),
                (report, dict(identity, patchStartPolicy="continuation"), st),
                (report, dict(identity, sources={}), st),
                (report, identity, dict(st, provenance={})),
                (report, identity, dict(st, structuralEquilibrium=dict(stats, identity={}))),
                (dict(report, structuralEquilibrium={}), identity, st)):
            with self.subTest(r), self.assertRaises(ValueError):
                verify._experimental_policy(r, cid, structure)
        regular = dict(provenance={})
        for effective in ("fast","reference"):
            fallback = dict(solveModeRequested="ultra_fast", solveModeEffective=effective,
                            solveModeFallbackReason="ultra_fast_numpy_scipy_unavailable")
            self.assertIsNone(verify._experimental_policy(fallback, {}, regular))
            for r, cid, structure in ((dict(fallback, experimental=True), {}, regular),
                                      (dict(fallback, solveModeFallbackReason=""), {}, regular),
                                      (fallback, identity, regular), (fallback, {}, st)):
                with self.subTest(r), self.assertRaises(ValueError):
                    verify._experimental_policy(r, cid, structure)
        # Archived 432 s runs identify the solver in the export and predate the public ledger.
        self.assertIsNone(verify._experimental_policy(dict(solveModeRequested="fast", solveModeEffective="fast"),
                                                      identity, st))

    def test_ultra_fast_native_gate_and_attempt_accounting(self):
        def candidate(selected, pilot):
            entry = segment(selected=selected, pilot=pilot)
            entry.pop("nativeWorkSteps")
            entry["equilibrium"]["method"] = "sparse_patch_equilibrium_reuse_v1"
            return entry
        accepted = candidate("equilibrium", 200)
        self.assertEqual(verify._continuation_steps(accepted, {}, policy="equilibrium"), ("equilibrium",100,200))
        rejected = candidate("reference", 100)
        self.assertEqual(verify._continuation_steps(rejected, {}, policy="equilibrium"), ("reference",100,200))
        for field in (dict(method="fixed_control_patch_continuation_v1"), dict(nativeResidualN=0.1),
                      dict(nativeThresholdN=0.3), dict(pilotSteps=0), dict(pilotSteps=True), dict(pilotSteps=101)):
            with self.subTest(field), self.assertRaises(ValueError):
                verify._continuation_steps(dict(accepted, equilibrium=dict(accepted["equilibrium"], **field)),
                                           {}, policy="equilibrium")
        with self.assertRaises(ValueError):
            verify._continuation_steps(dict(accepted, patchSteps=200, invocationSteps=200), {}, policy="equilibrium")

    def test_ultra_fast_requires_the_confirmed_same_depth_prediction_ancestor(self):
        target = segment(selected="equilibrium", pilot=100)
        target.update(ordinal=10, case=1)
        target["positionSelection"].update(case=1, requested_auto_id=50)
        source = "e" * 64
        target["equilibrium"].update(method="sparse_patch_equilibrium_reuse_v1",
                                     candidateBasis="cross_condition_inverse",
                                     predictionAnchorOrdinal=0, predictionAnchorReportSha256=source)
        self.assertEqual(verify._continuation_steps(target, {0: source}, policy="equilibrium"),
                         ("equilibrium", 100, 100))
        for ancestors in ({}, {0: "d" * 64}, {10: source}):
            with self.subTest(ancestors), self.assertRaises(ValueError):
                verify._continuation_steps(target, ancestors, policy="equilibrium")

    def test_ultra_fast_verifies_the_static_prefetch_code_and_public_anchor(self):
        target = segment(selected="equilibrium", pilot=100)
        target.update(ordinal=70, case=7)
        target["positionSelection"].update(case=7, requested_auto_id=110)
        target["provenance"]["grid"]["sources"] = {"tyres/tools/tyre_build_ultra_prefetch.py": "a" * 64}
        source = "e" * 64
        method = dict(method="sparse_patch_equilibrium_reuse_v1", candidateBasis="prefetched_independent_static",
                      prefetchAnchorOrdinal=0, prefetchAnchorReportSha256=source, staticCoefficientsSha256="b" * 64)
        target["equilibrium"].update(method)
        self.assertEqual(verify._continuation_steps(target, {0: source}, policy="equilibrium"),
                         ("equilibrium", 100, 100))
        for field in ("prefetchAnchorOrdinal", "prefetchAnchorReportSha256", "staticCoefficientsSha256"):
            altered = dict(target, equilibrium=dict(target["equilibrium"], **{field: None}))
            with self.subTest(field), self.assertRaises(ValueError):
                verify._continuation_steps(altered, {0: source}, policy="equilibrium")

    def test_ultra_fast_work_and_selections_only_in_this_invocation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            full = root/"current"/"result.json"
            def put(path, entry, ordinal, previous):
                entry.pop("nativeWorkSteps")
                if "equilibrium" in entry:
                    entry["equilibrium"]["method"] = "sparse_patch_equilibrium_reuse_v1"
                entry.update(ordinal=ordinal, test=ordinal)
                proof = entry["positionSelection"]
                proof.update(test=ordinal, requested_auto_id=40+ordinal)
                if ordinal==1:
                    proof["branch"]="restored_latest_test1"
                entry["provenance"].update(previous=previous, positionBranch=proof["branch"])
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps(entry))
                return path, entry
            ancestor, earlier = put(root/"prior"/"patch"/"segment-0000"/"result.json",
                                    segment(selected="equilibrium",pilot=100),0,None)
            one = verify.patch._link(ancestor,earlier)
            patched = full.parent/"patch"
            part, partial = put(patched/"segment-0000"/"result.json",
                                segment(50,50,selected="reference",pilot=100,complete=False),1,one)
            two_path, two_entry = put(patched/"segment-0001"/"result.json",
                                      segment(100,50,resumed=partial["checkpointManifestSha256"]),1,one)
            two = verify.patch._link(two_path,two_entry)
            three_path, three_entry = put(patched/"segment-0002"/"result.json",
                                          segment(selected="equilibrium",pilot=200),2,two)
            three = verify.patch._link(three_path,three_entry)
            terminals = {}
            for path,entry in ((ancestor,earlier),(two_path,two_entry),(three_path,three_entry)):
                _,count,actual=verify._continuation_steps(entry,{},policy="equilibrium")
                terminals[path] = entry,count,actual
            counts=dict(unattempted=1,equilibrium=1,reference=0)
            report=dict(patchInitialCompletedTestCount=1, completedPatchTestCount=3, patchInitialPartial=None,
                        patchProgress=dict(completed=dict(path=str(three_path),sha256=three["reportSha256"]),partial=None),
                        patchNativeWorkSteps=400,patchInvocationSteps=200,patchEquilibriumSelections=counts)
            def ledger(r):
                return verify._continuation_work(full,r,None,terminals,{},[one,two,three],policy="equilibrium")
            with mock.object(verify.patch,"_read_test",return_value=(part,partial,None,{})):
                self.assertEqual(ledger(report)["terminalSelections"],counts)
                for replacement in (dict(patchNativeWorkSteps=200),dict(patchInvocationSteps=100),
                                    dict(patchInitialCompletedTestCount=0),dict(patchInitialPartial={}),
                                    dict(patchEquilibriumSelections=dict(counts,reference=1)),
                                    dict(patchEquilibriumSelections=dict(counts,equilibrium=2)),
                                    dict(patchEquilibriumSelections=dict(counts,unattempted=True))):
                    with self.subTest(replacement), self.assertRaises(ValueError):
                        ledger(dict(report,**replacement))
                with self.assertRaises(ValueError):
                    ledger({k:v for k,v in report.items() if k!="patchInitialPartial"})

    def test_native_selection_and_fallback_cost(self):
        examples = (
            (segment(selected="equilibrium", pilot=100), ("equilibrium", 100, 100)),
            (segment(selected="equilibrium", pilot=200), ("equilibrium", 100, 200)),
            (segment(selected="reference", pilot=100), ("reference", 100, 200)),
            (segment(selected="reference", pilot=0), ("reference", 100, 100)),
            (segment(), ("unattempted", 100, 100)),
            (segment(invocation=50, resumed="b"*64), ("unattempted", 50, 50)),
        )
        for item, expected in examples:
            with self.subTest(expected):
                self.assertEqual(verify._continuation_steps(item, {}), expected)

    def test_reject_inconsistent_selection_and_cost(self):
        good = segment(selected="equilibrium", pilot=100)
        mutants = [
            {"nativeWorkSteps": 200}, {"invocationSteps": True}, {"patchSteps": 200},
            {"complete": False}, {"resumedFromManifestSha256": "c" * 64},
            {"equilibrium": dict(good["equilibrium"], nativeResidualN=0.0)},
            {"equilibrium": dict(good["equilibrium"], scipyVersion="other")},
            {"equilibrium": dict(good["equilibrium"], selected="reference")},
            {"equilibrium": dict(good["equilibrium"], factorSourceOrdinal=0)},
            {"positionSelection": dict(good["positionSelection"], selected_sha256="d" * 64)},
        ]
        for mutation in mutants:
            with self.subTest(mutation), self.assertRaises(ValueError):
                verify._continuation_steps(dict(good, **mutation), {})

    def test_mode_and_source_inventory(self):
        mode = "experimental_continuation"
        report = dict(solveModeRequested=mode, solveModeEffective=mode, patchStartPolicy="continuation")
        sources = {f"tyres/tools/tyre_build_patch_{module}.py": "c"*64
                   for module in ("continuation", "equilibrium", "static", "reuse")}
        identity = dict(patchStartPolicy="continuation", sources=sources,
                        patchSolverLibraries=dict(numpy=None, scipy=None))
        self.assertTrue(verify._continuation_policy(report, identity))
        self.assertFalse(verify._continuation_policy({}, {}))
        for r, cid in [(report, {}), ({}, identity), (dict(report, solveModeEffective="fast"), identity),
                       (report, dict(identity, sources={}))]:
            with self.subTest(r), self.assertRaises(ValueError):
                verify._continuation_policy(r, cid)

    def test_analytical_patch_requires_both_library_hashes_and_its_adapter(self):
        tangent = "tyres/tools/tyre_build_patch_tangent.py"
        keys = dict(tangentLibrarySha256="a" * 64, tangentManifestSha256="b" * 64)
        identity = dict(patchStartPolicy="equilibrium", sources={tangent: "c" * 64},
                        patchSolverLibraries=dict(numpy="2", scipy="1", **keys))
        verify._solver_inventory(identity, ())
        for mutation in (dict(sources={}), dict(patchStartPolicy="continuation"),
                         dict(patchSolverLibraries=dict(numpy="2", scipy="1", tangentLibrarySha256="a" * 64))):
            with self.subTest(mutation), self.assertRaises(ValueError):
                verify._solver_inventory(dict(identity, **mutation), ())

    def test_partial_resume_from_another_job(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            first = root / "earlier" / "patch" / "segment-0000" / "result.json"
            second = root / "later" / "patch" / "segment-0000" / "result.json"
            full = root / "later" / "result.json"
            partial = segment(50, 50, selected="reference", pilot=100, complete=False)
            terminal = segment(100, 50, resumed=partial["checkpointManifestSha256"])
            for path, data in ((first, partial), (second, terminal)):
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps(data))
            prior_ref = dict(path=str(first), sha256=verify.digest(first))
            terminal_ref = dict(path=str(second), sha256=verify.digest(second))
            link = verify.patch._link(second, terminal)
            report = dict(patchInitialCompletedTestCount=0, completedPatchTestCount=1, patchInitialPartial=prior_ref,
                          patchProgress=dict(completed=terminal_ref, partial=None),
                          patchInvocationSteps=50, patchNativeWorkSteps=50)
            terminals = {second: (terminal, 50, 50)}
            with mock.object(verify.patch, "_read_test", return_value=(first, partial, None, {})):
                summary = verify._continuation_work(full, report, None, terminals, {}, [link])
                self.assertEqual((summary["committedSteps"], summary["nativeWorkSteps"]), (50, 50))
                for mutation in (dict(patchNativeWorkSteps=200), dict(patchInitialPartial=None),
                                 dict(patchInitialCompletedTestCount=1), dict(patchInvocationSteps=100),
                                 dict(patchProgress=dict(completed=None, partial=None))):
                    with self.subTest(mutation), self.assertRaises(ValueError):
                        verify._continuation_work(full, dict(report, **mutation), None, terminals, {}, [link])
                changed = copy.deepcopy(report)
                changed["patchInitialPartial"]["sha256"] = "0"*64
                with self.assertRaises(ValueError):
                    verify._continuation_work(full, changed, None, terminals, {}, [link])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--phase", type=Path)
    cli.add_argument("--expected-source", type=Path)
    args = cli.parse_args()
    if bool(args.phase) != bool(args.expected_source):
        cli.error("--phase and --expected-source must be used together")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ContinuationVerifier)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit(1)
    if args.phase:
        print(json.dumps(verify.verify_continuation_phase(args.phase, args.expected_source), indent=2))
