"""Offline gates for the two supported native QSA profile sizes."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from capture_rf2_qsa_snapshot import selected_bulk_indices, tgm_profile


ROOT = Path(__file__).resolve().parents[2]
R1 = ROOT / "tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm"
SPORT = ROOT / "tyres/cache/tgm/BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm"


class QsaSnapshotProfiles(unittest.TestCase):
    def test_r1_original_bounds_unchanged(self):
        raw, profile = tgm_profile(R1)
        self.assertTrue(raw)
        self.assertEqual(len(profile), 69)
        self.assertEqual(selected_bulk_indices(69, 210), (0, 34, 14246))

    def test_stock_sport_bounds(self):
        raw, profile = tgm_profile(SPORT)
        self.assertTrue(raw)
        self.assertEqual(len(profile), 49)
        self.assertEqual(selected_bulk_indices(49, 122), (0, 24, 5832))

    def test_rejects_out_of_scope_node_count(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as directory:
            sample = Path(directory) / "short.tgm"
            sample.write_text("Geometry=(0.1,0.2,0.3)\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "49 or 69"):
                tgm_profile(sample)


if __name__ == "__main__":
    unittest.main()
