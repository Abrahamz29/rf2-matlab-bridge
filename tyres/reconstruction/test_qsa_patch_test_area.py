import math
import unittest

from tyres.reconstruction.qsa_patch_test_area import (
    initial_patch_load_density,
    patch_node_load_density_with_fallback,
    patch_profile_area,
)


class PatchTestAreaTests(unittest.TestCase):
    def test_endpoints_have_half_segment_and_middle_has_two_halves(self):
        # Two equal axial segments on a constant-radius 0.2 m profile.
        profile = ((0.0, 0.2), (0.1, 0.2), (0.2, 0.2))
        half = 0.05 * (0.2 * 2.0 * math.pi / 20.0)
        area = patch_profile_area(profile, 20)
        self.assertAlmostEqual(area[0], half)
        self.assertAlmostEqual(area[1], 2.0 * half)
        self.assertAlmostEqual(area[2], half)
        loads = ((2.0,) * 13, (2.0,) * 13, (2.0,) * 13)
        density = initial_patch_load_density(profile, 20, loads)
        self.assertAlmostEqual(density[0][0], 2.0 / half)
        self.assertAlmostEqual(density[1][12], 1.0 / half)

    def test_radial_segment_uses_mean_absolute_radius(self):
        profile = ((0.0, -0.1), (0.0, -0.3))
        expected = 0.1 * (0.2 * 2.0 * math.pi / 10.0)
        self.assertAlmostEqual(patch_profile_area(profile, 10)[0], expected)
        self.assertAlmostEqual(patch_profile_area(profile, 10)[1], expected)

    def test_degenerate_area_returns_zero_density(self):
        profile = ((0.0, 0.0), (0.0, 0.0))
        self.assertEqual(patch_profile_area(profile, 20), (0.0, 0.0))
        self.assertEqual(initial_patch_load_density(profile, 20, ((1.0,) * 13,) * 2), ((0.0,) * 13,) * 2)

    def test_rejects_bad_inputs(self):
        with self.assertRaises(ValueError):
            patch_profile_area(((0.0, float("nan")), (1.0, 2.0)), 20)
        with self.assertRaises(ValueError):
            initial_patch_load_density(((0.0, 0.2), (0.1, 0.2)), 20, ((1.0,) * 12,) * 2)

    def test_reverse_test_fallback_uses_position_interpolation(self):
        x = tuple((float(test),) * 13 for test in range(10))
        loads = tuple(((0.0 if test < 8 else -2.0 * test),) * 13 for test in range(10))
        result = patch_node_load_density_with_fallback(x, loads, 2.0)
        self.assertEqual(tuple(row[0] for row in result), tuple(-float(i) for i in range(10)))

    def test_fallback_requires_nonpositive_and_uses_double_next_when_unordered(self):
        x = tuple((0.0,) * 13 for _ in range(10))
        loads = tuple(((4.0 if test == 7 else -2.0 * test),) * 13 for test in range(10))
        result = patch_node_load_density_with_fallback(x, loads, 2.0)
        self.assertEqual(result[8][0], -8.0)
        self.assertEqual(result[9][0], -9.0)
        self.assertEqual(result[7][0], 2.0)  # Positive original load bypasses fallback.
        self.assertEqual(result[6][0], 0.0)  # 2*2 - (-8) is capped to zero.
        self.assertEqual(result[5][0], -2.0)

    def test_zero_area_and_invalid_record_shape(self):
        x = tuple((float(test),) * 13 for test in range(10))
        loads = tuple((3.0,) * 13 for _ in range(10))
        result = patch_node_load_density_with_fallback(x, loads, 0.0)
        self.assertEqual(result, ((0.0,) * 13,) * 10)
        with self.assertRaises(ValueError):
            patch_node_load_density_with_fallback(x[:-1], loads, 1.0)


if __name__ == "__main__":
    unittest.main()
