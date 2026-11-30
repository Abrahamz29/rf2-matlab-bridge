"""Real native-state fixture for bounded LookupV2 baseline header arithmetic."""
import unittest

from tyres.tools.audit_sport_case0_header0_8_from_state import CAPTURE, TGM, audit


class SportCase0BaselineHeaderTest(unittest.TestCase):
    def test_native_solved_state_reproduces_eight_header_words(self):
        if not CAPTURE.exists() or not TGM.exists():
            self.skipTest("Retained Sport225 fixture unavailable")
        result = audit()
        self.assertEqual(result["native_state_count"], 11956)
        self.assertEqual(result["exact_words"], 8)
        self.assertEqual(result["total_words"], 8)
        self.assertIsNone(result["first_mismatch"])


if __name__ == "__main__":
    unittest.main()
