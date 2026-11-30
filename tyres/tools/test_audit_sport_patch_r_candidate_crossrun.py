"""Real-packet check for the two-run Sport225 PatchR candidate audit."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.tools.audit_sport_patch_r_candidate_crossrun import RAW, PROCESSED, audit


@unittest.skipUnless(RAW.is_dir() and PROCESSED.is_dir(),
                     "Retained Sport225 native packets unavailable")
class PatchRCandidateCrossrunTest(unittest.TestCase):
    def test_complete_candidate_repeats_with_same_native_r0(self):
        report = audit()
        self.assertEqual(report["first16_header_words_exact"], 160)
        self.assertEqual(report["selected_center_words_exact"], 4)
        self.assertEqual(report["center_words_exact"], 50)
        self.assertEqual(report["candidate_r16_crossrun_exact"], 16)
        self.assertTrue(report["native_final_r0_exact"])
        self.assertEqual(report["observed_final_r_fields"], 1)


if __name__ == "__main__":
    unittest.main()
