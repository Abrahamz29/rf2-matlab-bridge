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
