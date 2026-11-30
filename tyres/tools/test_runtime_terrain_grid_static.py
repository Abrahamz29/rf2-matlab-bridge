"""Small synthetic checks for the isolated static grid rules."""
import struct
import unittest

from tyres.tools.runtime_terrain_grid_static import (
    decode_grid_primitive, should_replace_height, special_triangle_height,
    triangle_grid_rectangle,
)


class GridStaticTests(unittest.TestCase):
    def test_index_order_and_clamp(self):
        rectangle = triangle_grid_rectangle(
            (-0.2, 1.2, 2.1), (3.0, 4.4, 5.0), 0.0, 0.0, 1.0)
        self.assertEqual((rectangle.min_x, rectangle.max_x,
                          rectangle.min_z, rectangle.max_z), (0, 2, 3, 5))
        self.assertEqual(rectangle.indices(7),
                         (3, 4, 5, 10, 11, 12, 17, 18, 19))

    def test_truncation_toward_zero_and_empty(self):
        rectangle = triangle_grid_rectangle((-1.9, -0.8, 0.2),
                                            (0.0, 0.0, 0.0), 0.0, 0.0, 1.0)
        self.assertEqual((rectangle.min_x, rectangle.max_x), (0, 0))
        self.assertIsNone(triangle_grid_rectangle((7.1, 8.0, 9.0),
                                                  (0.0, 0.0, 0.0), 0.0, 0.0, 1.0))

    def test_binary32_bound_before_truncation(self):
        # The binary64 maximum lies below 1; binary32 rounding reaches 1.
        near_one = 1.0 - 2**-25
        rectangle = triangle_grid_rectangle((near_one,) * 3, (0.0,) * 3,
                                            0.0, 0.0, 1.0)
        self.assertEqual((rectangle.min_x, rectangle.max_x), (1, 1))

    def test_record_fields(self):
        record = bytearray(24)
        struct.pack_into("<3I", record, 0, 2, 3, 4)
        record[12] = 0x08
        struct.pack_into("<3b", record, 13, -7, 0, 127)
        record[19] = 9
        self.assertEqual(decode_grid_primitive(bytes(record)),
                         ((2, 3, 4), (-7, 0, 127), 9))

    def test_height_tie_and_eligibility(self):
        self.assertTrue(should_replace_height(1.0, 0.0, None))
        self.assertTrue(should_replace_height(1.0, 0.5, 0.0))
        self.assertFalse(should_replace_height(1.0, 0.0, 0.0))
        self.assertFalse(should_replace_height(1.0, 1.0, None))
        self.assertFalse(should_replace_height(1.0, 1.1, None))

    def test_special_triangle_planar_height_and_material_float32(self):
        vertices = ((0.0, 0.0, 0.0), (1.0, 0.1, 0.0),
                    (0.0, 0.2, 1.0))
        seen = []
        def reciprocal(value):
            seen.append(value)
            return 1.0 / value

        value = special_triangle_height(vertices, 0.25, 0.25, 1.0,
                                        (0, 0, 0), 0.02, reciprocal)
        f32_material = struct.unpack("<f", struct.pack("<f", 0.02))[0]
        self.assertAlmostEqual(value, 0.075 - f32_material, places=14)
        f32 = lambda x: struct.unpack("<f", struct.pack("<f", x))[0]
        self.assertEqual(seen, [f32(0.500001), f32(0.750001), f32(0.750001)])

    def test_special_triangle_coefficient_pair_weights_and_rejection(self):
        vertices = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0),
                    (0.0, 0.0, 1.0))
        calls = []
        def fixed_reciprocal(value):
            calls.append(value)
            return 1.0

        height = special_triangle_height(vertices, 0.25, 0.25, 1.0,
                                         (16, 32, -8), 0.0, fixed_reciprocal)
        expected = (0.5 * 2 * 0.25 * (16 / 8192) +
                    0.25 * 2 * 0.25 * (32 / 8192) +
                    0.25 * 2 * 0.5 * (-8 / 8192))
        self.assertEqual(height, expected)
        self.assertEqual(len(calls), 3)
        self.assertIsNone(special_triangle_height(vertices, 0.8, 0.8, 1.0,
                                                  (0, 0, 0), 0.0, fixed_reciprocal))
        self.assertEqual(len(calls), 3)


if __name__ == "__main__":
    unittest.main()
