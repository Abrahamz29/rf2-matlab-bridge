"""Small arithmetic and layout checks for the native initial segment writer."""
import struct
import unittest

from .runtime_initial_segments import initial_angle_pairs, initial_segments


class InitialSegmentsTest(unittest.TestCase):
    def test_source_sample_order_and_signed_zero(self):
        profiles = ((0.5 + i / 8, -0.25, 0.25, -1.0) for i in range(7))
        angles = ((0.0, 1.0),) + ((1.0, 0.0),) * 71
        rows = initial_segments(tuple(profiles), 0.125, angles)
        self.assertEqual(len(rows), 504)
        self.assertEqual(rows[0][0], 0.46875)
        self.assertEqual(rows[0][2], -0.125)
        self.assertEqual(rows[0][3], 0.5)
        self.assertEqual(rows[0][5], -0.25)
        self.assertEqual(rows[1][3], 0.625)
        self.assertEqual(struct.pack('<d', rows[0][4]), struct.pack('<d', -0.0))
        self.assertEqual(rows[7][4], -0.25)

    def test_rejects_incomplete_profiles_and_angles(self):
        with self.assertRaises(ValueError):
            initial_segments(((0.0, 0.0, 0.0, 0.0),) * 6, 0.12, ((0.0, 1.0),) * 72)
        with self.assertRaises(ValueError):
            initial_segments(((0.0, 0.0, 0.0, 0.0),) * 7, 0.12, ((0.0, 1.0),) * 71)
        with self.assertRaises(ValueError):
            initial_angle_pairs(float('nan'), 1.0/72)


if __name__ == '__main__':
    unittest.main()
