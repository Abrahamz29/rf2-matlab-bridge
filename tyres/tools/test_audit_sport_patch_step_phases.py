"""Optional regression against the bounded native Sport225 first-step capture."""
from pathlib import Path
import unittest

from tyres.tools.audit_sport_patch_step_phases import audit


CAPTURE = (Path(__file__).resolve().parents[2] /
           "tyres/output/reconstruction/sport225-patch-step-20261130-41896")


@unittest.skipUnless((CAPTURE / "manifest.json").is_file(),
                     "Local native first-step capture is unavailable")
class NativeSportPatchStepAudit(unittest.TestCase):
    def test_same_state_force_stages_and_scheduler_width(self):
        report = audit(CAPTURE)
        self.assertTrue(report["state_entry_equal"])
        self.assertEqual(tuple(row["scheduler"]["step_counter"]
                               for row in report["phase_observations"]),
                         (122800,) * 4)
        self.assertTrue(all(row["changed_nodes"] == 0 for row in
                            report["static_position_velocity_mass_differences"].values()))
        self.assertEqual(report["force"]["entry_to_bulk"]["changed_nodes"], 11956)
        self.assertEqual(report["force"]["bulk_to_exit"]["changed_nodes"], 11956)


if __name__ == "__main__":
    unittest.main()
