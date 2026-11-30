"""Small synthetic checks for the isolated static grid rules."""
import struct
import unittest

from tyres.tools.runtime_terrain_grid_static import (
    decode_grid_primitive, should_replace_height, triangle_grid_rectangle,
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


if __name__ == "__main__":
    unittest.main()
