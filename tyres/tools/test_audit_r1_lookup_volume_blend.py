"""Real-fixture check of all stored R1 PatchR-to-LookupV2 volume fields."""
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.tools.audit_r1_lookup_volume_blend import R1, audit


class R1LookupVolumeBlendTest(unittest.TestCase):
    def test_all_stored_grid_records(self):
        if not R1.exists():
            self.skipTest("Retained local R1 fixture unavailable")
        report = audit()
        self.assertEqual(report["grid_shape"], (5, 3, 4))
        self.assertEqual(report["generated_header9_11_exact"], 180)
        self.assertEqual(report["generated_header9_11_total"], 180)
        self.assertEqual(report["header8_preserved_exact"], 60)
        self.assertEqual(report["patch_checksums_valid"], 11)
        self.assertIsNone(report["first_mismatch"])


if __name__ == "__main__":
    unittest.main()
