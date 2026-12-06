"""Verify exact native-order branch selection and immutable coordinate admission."""
import json
import math
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction import qsa_patch_warm_start_v1 as reference
from tyres.tools.tyre_build_grid_patch_resident import _Coordinates, _Terminal, _select_verified


def terminal(ordinal, positions):
    return _Terminal.verified((None, {"ordinal": ordinal}), positions, 1., 1., ())


def words(positions):
    return b"".join(struct.pack("<ddd", *p) for p in positions)


class ResidentWarmCoordinates(unittest.TestCase):
    def test_positions_proof_and_signed_zero(self):
        structural = 20
        fresh = [(0., -0., 0.1), (0.25, 0.5, 0.75)]
        latest = [(-0., 0., 5e-324), (1., -2., 4.)]
        previous = [(0., -0., 1e-323), (-1., -2., -4.)]
        captured = _Coordinates.verified(fresh)
        for case in range(11):
            for test in range(10):
                ordinal = case * 10 + test
                last = terminal(ordinal - 1, latest) if test else None
                prior = terminal(ordinal - 2, previous) if test >= 2 else None
                cache = reference.PatchPositionCache(structural + ordinal - 1, latest,
                    structural + ordinal - 2 if prior else None, previous if prior else None) if test else None
                old = reference.select_patch_start_positions(case=case, test=test,
                    structural_test_count=structural, fresh_positions=fresh, cache=cache)
                new = _select_verified(case, test, structural, captured, last, prior)
                with self.subTest(case=case, test=test):
                    self.assertEqual(words(old.positions), words(new.positions))
                    self.assertEqual(json.dumps(old.proof), json.dumps(new.proof))
                    self.assertEqual(old.branch, new.branch)
                    if test >= 2:
                        self.assertEqual(words(new.positions)[:24], struct.pack("<ddd", -0., 0., 0.))

    def test_cache_fallback_and_invalid_predecessor(self):
        fresh = _Coordinates.verified([(1., 2., 3.)])
        latest = terminal(1, fresh.rows)
        for prior in (None, terminal(0, fresh.rows * 2), terminal(7, fresh.rows)):
            previous_id = 5 + prior.row[1]["ordinal"] if prior else None
            old = reference.select_patch_start_positions(case=0, test=2, structural_test_count=5,
                fresh_positions=fresh.rows, cache=reference.PatchPositionCache(6, fresh.rows,
                    previous_id, prior.coordinates.rows if prior else None))
            new = _select_verified(0, 2, 5, fresh, latest, prior)
            self.assertEqual(json.dumps(old.proof), json.dumps(new.proof))
            self.assertEqual(words(old.positions), words(new.positions))
        with self.assertRaises(ValueError):
            _select_verified(0, 1, 5, fresh, latest, None)

    def test_input_validation_and_separate_overflow(self):
        for bad in ([], [(1, 0., 0.)], [(0., 1.)], [(math.inf, 0., 0.)], [(0., math.nan, 0.)]):
            with self.subTest(bad), self.assertRaises(ValueError):
                _Coordinates.verified(bad)
        raw = [[-0., 2., 3.]]
        frozen = _Coordinates.verified(raw)
        raw[0][0] = 9.
        self.assertEqual(words(frozen.rows), struct.pack("<ddd", -0., 2., 3.))
        self.assertEqual(frozen.digest, reference.positions_sha256(frozen.rows))
        big = [(sys.float_info.max, 0., 0.)]
        with self.assertRaises(ValueError):
            _select_verified(0, 2, 5, frozen, terminal(1, big), terminal(0, big))


if __name__ == "__main__":
    unittest.main()
