"""Short-gate archive acceptance, including ordinary 20/40-step partial checkpoints."""
import copy
import unittest
from unittest.mock import patch

from tyres.tools import tyre_build_short_confirmation as gate
from tyres.tools.tyre_build_grid_patch import _ARCHIVE_WRITER_GENERATIONS, _matches_grid


def test_archive_requires_one_complete_writer_generation():
    release, traced, _ = _ARCHIVE_WRITER_GENERATIONS
    expected = dict(sources={source: "a" * 64 for source in release},
                    shortPatchConfirmation={"method": gate.METHOD})
    stored = dict(expected, sources={source: hashes[0] for source, hashes in release.items()})
    assert _matches_grid(stored, expected, archived_equilibrium_export=True)
    mixed = dict(stored, sources={**stored["sources"], gate.SOURCE: traced[gate.SOURCE][0]})
    assert not _matches_grid(mixed, expected, archived_equilibrium_export=True)


def report(steps=20):
    digest = "a" * 64
    samples = [dict(step=k, residualN=.3, ramp=1.) for k in range(5, steps + 1, 5)]
    checks = [dict(step=20, refreshedResidualN=.4 if steps == 20 else 1.1)]
    if steps == 40:
        checks.append(dict(step=40, refreshedResidualN=.4))
    evidence = dict(method=gate.METHOD, thresholdN=1., samples=samples, checkedGateSteps=checks,
                    acceptedSteps=steps, fallbackTo100=False, basis=gate.BASES[0], anchorOrdinal=0,
                    anchorReportSha256=digest, staticCoefficientsSha256=digest, initialResidualN=.2)
    identity = dict(method=gate.METHOD, binarySha256=digest, manifestSha256=digest)
    grid = dict(patchStartPolicy="equilibrium", sources={gate.SOURCE: digest}, shortPatchConfirmation=identity)
    return dict(patchSteps=steps, invocationSteps=steps, ordinal=10, test=0, complete=True,
                completion=dict(complete=True, combined_error=.3, threshold=1.), adaptiveHistory=dict(counter=steps),
                provenance=dict(positionBranch="certified_patch_equilibrium", grid=grid, initializedAdaptiveCounter=0,
                                shortGateEvidence=copy.deepcopy(evidence)),
                equilibrium=dict(selected="equilibrium", candidateBasis=gate.BASES[0], pilotSteps=steps,
                                 nativeResidualN=.3, nativeThresholdN=1., staticResidualN=.2, predictionAnchorOrdinal=0,
                                 predictionAnchorReportSha256=digest, staticCoefficientsSha256=digest, shortGate=evidence))


class ShortPatchArchives(unittest.TestCase):
    def test_completed_and_partial(self):
        for steps in (20, 40):
            self.assertTrue(gate.validate_short_report(report(steps)))
            self.assertFalse(gate.validate_short_report(dict(patchSteps=steps, complete=False)))
        self.assertFalse(gate.validate_short_report(dict(patchSteps=100, complete=True)))

    def test_rejects_malformed_samples_even_in_earlier_window(self):
        for field, value in (("ramp", -1e-12), ("ramp", 1.01), ("ramp", float("nan")), ("ramp", True),
                             ("residualN", -1.), ("residualN", float("inf")), ("residualN", 10 ** 400),
                             ("step", 8), ("step", 5.0)):
            with self.subTest(field=field, value=value):
                row = report(40)
                e = row["equilibrium"]["shortGate"]
                e["samples"][0][field] = value
                row["provenance"]["shortGateEvidence"] = copy.deepcopy(e)
                with self.assertRaises(ValueError):
                    gate.validate_short_report(row)

    def test_all_refreshes_and_anchor_are_bound(self):
        for mutate in (lambda e: e["checkedGateSteps"].pop(0),
                       lambda e: e["checkedGateSteps"][0].update(refreshedResidualN=.4),
                       lambda e: e["checkedGateSteps"][-1].update(refreshedResidualN=1.5),
                       lambda e: e.update(anchorOrdinal=2), lambda e: e.update(initialResidualN=.19),
                       lambda e: e.update(samples=e["samples"] * 2)):
            row = report(40)
            e = row["equilibrium"]["shortGate"]
            mutate(e)
            row["provenance"]["shortGateEvidence"] = copy.deepcopy(e)
            with self.assertRaises(ValueError):
                gate.validate_short_report(row)

    def test_identity_counter_and_work(self):
        for mutate in (lambda r: r["provenance"]["grid"].update(patchStartPolicy="reference"),
                       lambda r: r["adaptiveHistory"].update(counter=100),
                       lambda r: r["equilibrium"].update(pilotSteps=100),
                       lambda r: r["equilibrium"].update(candidateBasis="fresh")):
            row = report()
            mutate(row)
            with self.assertRaises(ValueError):
                gate.validate_short_report(row)

    def test_optional_sidecar_fails_closed(self):
        for error in (OSError("missing dependency"), ValueError("foreign source hashes")):
            with patch.object(gate, "load_sidecar", side_effect=error):
                self.assertIsNone(gate.load_encoder("core"))


if __name__ == "__main__":
    unittest.main()
