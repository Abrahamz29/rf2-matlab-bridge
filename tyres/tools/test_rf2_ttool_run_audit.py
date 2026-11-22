from pathlib import Path
import tempfile
import unittest
from rf2_ttool_run_audit import audit


class AuditTests(unittest.TestCase):
    def test_preserves_indices_and_does_not_infer_convergence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.csv"
            path.write_text("Realtime Test Index,Vertical Force (N),Patch Area (m^2),Goal Load (N)\n0.7272176349,0,0,-1\n1.7272176351,5000,0.01,5000\n")
            result = audit(path)
            self.assertEqual(result["loaded_rows"], 1)
            self.assertEqual(result["rows"][0]["test_index_raw"], "0.7272176349")
            self.assertEqual(result["rows"][1]["absolute_load_error_n"], 0)
            self.assertEqual(result["rows"][1]["convergence"], "unknown")

    def test_missing_and_nonfinite_are_unknown(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.csv"
            path.write_text("Vertical Force (N)\nnan\n")
            result = audit(path)
            self.assertIsNone(result["rows"][0]["loaded"])
            self.assertIn("Realtime Test Index", result["missing_columns"])

    def test_empty_csv(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.csv"
            path.write_text("")
            self.assertEqual(audit(path)["row_count"], 0)


if __name__ == "__main__":
    unittest.main()
