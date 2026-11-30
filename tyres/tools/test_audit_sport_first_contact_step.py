"""Optional real-capture regression for first positive Sport225 contact."""
from pathlib import Path
import unittest

from tyres.tools.audit_sport_first_contact_step import audit


CAPTURE = (Path(__file__).resolve().parents[2] /
           "tyres/output/reconstruction/sport225-first-contact-20261130-56536")


@unittest.skipUnless((CAPTURE / "manifest.json").is_file(),
                     "Local first-positive native capture is unavailable")
class NativeFirstContactAudit(unittest.TestCase):
    def test_trigger_and_caller_integration(self):
        report = audit(CAPTURE)
        self.assertEqual(report["step"], 538)
        self.assertEqual(report["positive_scalar_count"],
                         {"force_entry": 0, "post_bulk": 0,
                          "force_exit": 1, "step_exit": 1})
        self.assertEqual(report["positive_details"][0]["node_index"], 73)
        self.assertTrue(report["positive_details"][0]["bitwise_equal"])
        self.assertEqual(report["caller_integration"]["force"]["changed_nodes"], 0)
        self.assertEqual(report["caller_integration"]["position"]["changed_nodes"], 11956)
        self.assertEqual(report["caller_integration"]["velocity"]["changed_nodes"], 11956)


if __name__ == "__main__":
    unittest.main()
