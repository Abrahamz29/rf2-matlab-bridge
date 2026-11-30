"""Focused byte-level checks for the bounded bulk-cell comparator."""
import struct
import unittest

from tyres.tools.compare_native_fy_bulk_seed import _compare_words


class BulkWordComparisonTest(unittest.TestCase):
    def test_exact_payload(self):
        raw = struct.pack("<3d", 1.0, -2.0, 3.5)
        result = _compare_words(raw, raw)
        self.assertEqual((result["exact_words"], result["words"]), (3, 3))
        self.assertEqual(result["mismatch_count"], 0)

    def test_first_mismatch_reports_native_cell_offset(self):
        predicted = struct.pack("<3d", 1.0, 2.0, 3.0)
        native = struct.pack("<3d", 1.0, 2.25, 3.0)
        result = _compare_words(predicted, native)
        self.assertEqual(result["exact_words"], 2)
        self.assertEqual(result["first_mismatches"][0]["byte_offset"], 0x48)
        self.assertEqual(result["max_abs"], 0.25)


if __name__ == "__main__":
    unittest.main()
