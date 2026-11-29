"""Analytic boundaries for the prepared 98f150 segment writer."""
import math
import struct
import unittest

from runtime_segment_producer import produce_segments, SEGMENT_COUNT


IDENTITY = (1., 0., 0., 0., 1., 0., 0., 0., 1.)
ANGLES = tuple((1., 0.) for _ in range(72))
MAP = tuple(range(SEGMENT_COUNT))


class SegmentProducerTests(unittest.TestCase):
    def test_profile_widening_mapping_and_angle(self):
        profile = (0.3, 0.2, 0.1, 0.05)
        profiles = (profile,) + ((0., 0., 0., 0.),) * 6
        angles = ((0., 1.),) + ANGLES[1:]
        mapping = tuple(reversed(MAP))
        output = produce_segments(profiles, (1., 2., 3.), IDENTITY, angles,
                                  0.4, 0., mapping)
        x, r, nx, nr = (struct.unpack('<f', struct.pack('<f', v))[0] for v in profile)
        scale = 1.033
        # First angular direction is +Z; axial direction is +X.
        self.assertEqual(output[503][0], ((x - nx * 0.4) + 1., 2.,
                                          ((r - nr * 0.4) + 3.)))
        self.assertEqual(output[503][1], ((x * scale) + 1., 2., (r * scale) + 3.))
        self.assertEqual(output[502][0], (1., 2., 3.))
        self.assertEqual(len(output), 504)

    def test_last_profile_z_rounding_order(self):
        profiles = ((0., 0., 0., 0.),) * 6 + ((-1e16, 1., 0., 0.),)
        # Axial and first radial basis both point along Z. This intentionally
        # isolates the caller's last-profile Z arithmetic association.
        orient = (0., 0., 0., 0., 0., 0., 1., 1., 0.)
        x = struct.unpack('<f', struct.pack('<f', -1e16))[0]
        xe = x * 1.033
        output = produce_segments(profiles, (0., 0., -xe), orient, ANGLES,
                                  0., 0., MAP)
        native_z = output[6][1][2]
        wrong_decompiler_grouping = (1.033 - xe) + xe
        self.assertEqual(native_z, 1.033)
        self.assertNotEqual(native_z, wrong_decompiler_grouping)

    def test_invalid_bounded_inputs(self):
        profiles = ((0., 0., 0., 0.),) * 7
        args = (profiles, (0., 0., 0.), IDENTITY, ANGLES, 0., 0., MAP)
        with self.assertRaisesRegex(ValueError, 'permutation'):
            produce_segments(*args[:-1], (0,) * SEGMENT_COUNT)
        with self.assertRaisesRegex(ValueError, 'float32'):
            produce_segments(((math.inf, 0., 0., 0.),) + profiles[1:], *args[1:])
        with self.assertRaisesRegex(ValueError, 'angle'):
            produce_segments(*args[:3], ANGLES[:-1], *args[4:])


if __name__ == '__main__':
    unittest.main()
