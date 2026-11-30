"""Narrow arithmetic and bypass checks for the retained 9906f0 caller."""

import math
import struct
import unittest

from tyres.reconstruction.runtime_grid_height_correction import (
    correct_grid_heights, helper_arguments,
)


class GridHeightCorrectionTest(unittest.TestCase):
    def test_binary32_sequence_and_null_bypass(self):
        points = [(4.0, 1.0, 5.0)] + [(0.0, -0.0, 0.0)] * 48
        material_ids = [7] + [None] * 48
        returns = [( -0.31830987334251404, 1.0000001192092896)] + [None] * 48
        result = correct_grid_heights(
            points, material_ids, {7: 1.5}, returns,
            k_binary32=0.31830987334251404,
        )
        # Independent expected word: round32(1.0000001192*k) =
        # 0.3183099031, then +(-k) = 2^-25, then *1.5 = 3*2^-26.
        self.assertEqual(struct.pack('<d', result[0][1]),
                         struct.pack('<d', 1.0 + 4.470348358154297e-08))
        self.assertEqual(result[0][0::2], points[0][0::2])
        self.assertEqual(struct.pack('<d', result[1][1]), struct.pack('<d', -0.0))
        self.assertEqual(result[1:], tuple(points[1:]))

    def test_helper_argument_multiply_order(self):
        frequency = 76.37982415147164
        x = -48986.19485211566
        points = [(x, 0.0, 2.0)] + [(0.0, 0.0, 0.0)] * 48
        arguments = helper_arguments(
            points, [4] + [None] * 48, {4: frequency}, pi_binary64=math.pi,
        )
        self.assertEqual(struct.pack('<d', arguments[0][1][0]).hex(),
                         'f70855fa796b66c1')
        self.assertNotEqual(arguments[0][1][0], frequency * (math.pi * x))
        self.assertEqual(arguments[1:], (None,) * 48)

    def test_missing_helper_and_material_are_rejected(self):
        points = [(0.0, 0.0, 0.0)] * 49
        ids = [1] + [None] * 48
        with self.assertRaisesRegex(ValueError, 'Two helper'):
            correct_grid_heights(points, ids, {1: 1.0}, [None] * 49,
                                 k_binary32=1.0)
        with self.assertRaisesRegex(ValueError, 'material frequency'):
            helper_arguments(points, ids, {}, pi_binary64=math.pi)


if __name__ == '__main__':
    unittest.main()
