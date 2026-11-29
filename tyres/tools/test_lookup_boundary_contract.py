"""Boundary contracts for the prepared LookupV2-to-Runtime52 interpolation."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "reconstruction"))
from lookup_runtime import Axis, corners, f32, interpolate_coefficients, interpolate_runtime52


class LookupBoundaryContractTests(unittest.TestCase):
    def test_observed_r1_axis_policy_clamps_both_ends(self):
        # The three R1 runtime axes in the retained linked-contact snapshot all
        # have native policy (low_scale, low_min, high_scale, high_max)=(1,0,1,1).
        axes = (
            Axis((0.0, 145000.0, 210000.0, 275000.0, 350000.0), 1, 0, 1, 1),
            Axis((273.15, 348.15, 423.15), 1, 0, 1, 1),
            Axis((0.0, 20400.0, 43066.7, 68000.0), 1, 0, 1, 1),
        )
        self.assertEqual(axes[0].interval(-1000), (0, 0.0))
        self.assertEqual(axes[1].interval(500), (1, 1.0))
        self.assertEqual(axes[2].interval(100000), (2, 1.0))
        indices, weights = corners(axes, (-1000, 500, 100000))
        self.assertEqual(indices[-1], 23)  # The unused upper-pressure corner.
        self.assertEqual([(i, w) for i, w in zip(indices, weights) if w], [(11, 1.0)])

    def test_mixed_clamp_and_interior_runtime52(self):
        axes = [Axis((0, 1, 2)), Axis((0, 1)), Axis((0, 1, 2))]
        table = [[float(row)] * 52 for row in range(18)]
        indices, weights = corners(axes, (-1, 2, 1.25))
        self.assertEqual([(i, w) for i, w in zip(indices, weights) if w],
                         [(4, 0.75), (5, 0.25)])
        self.assertEqual(interpolate_runtime52(table, axes, (-1, 2, 1.25)), [4.25] * 52)
        self.assertEqual(interpolate_coefficients(table, axes, (-1, 2, 1.25)), [4.25] * 4)

    def test_explicit_extrapolation_is_not_silently_clamped(self):
        axes = [Axis((0, 1), low_scale=0.5, low_min=-2, high_scale=2, high_max=3),
                Axis((0, 1)), Axis((0, 1))]
        query = (-1, 0.5, 0.25)
        indices, weights = corners(axes, query)
        self.assertEqual(indices, list(range(8)))
        self.assertAlmostEqual(sum(weights), 1.0)
        self.assertTrue(any(w < 0 for w in weights))
        table = [[float(row)] * 52 for row in range(8)]
        self.assertEqual(interpolate_coefficients(table, axes, query), [-0.75] * 4)
        self.assertEqual(interpolate_runtime52(table, axes, query), [f32(-0.75)] * 52)


if __name__ == "__main__":
    unittest.main()
