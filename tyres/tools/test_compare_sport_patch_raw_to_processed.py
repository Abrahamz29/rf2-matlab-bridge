"""Optional real-native-capture regression for the PatchV1 raw-to-D boundary."""
from pathlib import Path
import unittest

from tyres.tools.compare_sport_patch_raw_to_processed import compare


ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "tyres/output/reconstruction/sport225-patch-raw-20261130-18132"
PROCESSED = ROOT / "tyres/output/reconstruction/sport225-onepoint-patch-case0-20261130"


@unittest.skipUnless((RAW / "manifest.json").is_file() and
                     (PROCESSED / "manifest.json").is_file(),
                     "Local native capture pair is unavailable")
class RealSportPatchRawParity(unittest.TestCase):
    def test_native_raw_record_to_processed_record(self):
        report = compare(RAW, PROCESSED)
        self.assertEqual(report["raw_test_ids"], tuple(range(5, 15)))
        self.assertEqual(report["plane_sweep"]["max_formula_error_m"], 0.0)
        for row in report["sample_from_solved_outer_state"]:
            self.assertEqual(row["depth"]["exact"], 637)
            self.assertEqual(row["load"]["exact"], 637)
        for field in range(4):
            parity = report["field_comparison"][str(field)]["replay_vs_processed"]
            self.assertEqual(parity["exact"], 6370)
            self.assertEqual(parity["max_abs"], 0.0)


if __name__ == "__main__":
    unittest.main()
