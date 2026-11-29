import struct
import unittest

from tyres.reconstruction.patch_legacy_expand import expand_payload, expand_row


class PatchLegacyExpandTests(unittest.TestCase):
    def test_extrapolates_three_ends_and_preserves_middle(self):
        self.assertEqual(expand_row((1, 2, 3, 4, 5, 6, 7)),
                         (0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 8, 8))

    def test_rows_are_independent_and_depth_major(self):
        rows = [tuple(float(i * 10 + j) for j in range(7)) for i in range(12)]
        payload = b''.join(struct.pack('<7f', *row) for row in rows)
        expanded = expand_payload(payload, nodes=1)
        self.assertEqual(len(expanded), 12 * 13 * 4)
        for i, row in enumerate(rows):
            self.assertEqual(struct.unpack_from('<13f', expanded, i * 13 * 4), expand_row(row))

    def test_shape_gate(self):
        with self.assertRaises(ValueError):
            expand_payload(b'\0' * 27, nodes=1)
        with self.assertRaises(ValueError):
            expand_row((1, 2))


if __name__ == '__main__':
    unittest.main()
