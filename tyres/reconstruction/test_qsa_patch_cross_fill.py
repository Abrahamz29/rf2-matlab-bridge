import unittest

from tyres.reconstruction.qsa_patch_cross_fill import fill_patch_contact_records


def blank(count):
    return [[[[float(t), float(p), float(c), 0.0] for c in range(13)]
             for p in range(count)] for t in range(10)]


class PatchCrossFillTests(unittest.TestCase):
    def test_copies_all_ten_records_from_first_positive_last_test_source(self):
        records = blank(5)
        for t in range(10):
            records[t][1][4] = [float(t + 20), 1.0, 4.0, float(t + 1)]
        result = fill_patch_contact_records(records)
        for t in range(10):
            self.assertEqual(result[t][0][3], tuple(records[t][1][4]))
        self.assertEqual(records[9][0][3][3], 0.0)  # Input stays untouched.

    def test_high_circum_index_scans_backward(self):
        records = blank(5)
        records[9][1][5][3] = 2.0
        records[9][1][7][3] = 3.0
        result = fill_patch_contact_records(records)
        self.assertEqual(result[9][0][6], tuple(records[9][1][5]))

    def test_far_endpoint_is_not_a_candidate(self):
        records = blank(3)
        records[9][2][4][3] = 1.0
        result = fill_patch_contact_records(records)
        self.assertEqual(result[9][0][4][3], 0.0)
        self.assertEqual(result[9][1][4][3], 0.0)

    def test_rejects_malformed_records(self):
        with self.assertRaises(ValueError):
            fill_patch_contact_records(blank(2))
        records = blank(3)
        records[0][0].pop()
        with self.assertRaises(ValueError):
            fill_patch_contact_records(records)


if __name__ == '__main__':
    unittest.main()
