"""Integrity gates for the bounded Case-1 series runner."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tyres.tools.run_sport_case1_series import verified_pair


class VerifiedPairTests(unittest.TestCase):
    def test_hash_counter_identity_and_progress(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            report_path = root / "batch.json"
            checkpoint = root / "batch.checkpoint"
            checkpoint.mkdir()
            manifest_path = checkpoint / "manifest.json"
            manifest_path.write_text(json.dumps({"provenance": {"entry_recomputes": 0}}))
            report = {"checkpoint_manifest_sha256": hashlib.sha256(
                          manifest_path.read_bytes()).hexdigest(),
                      "entry_recomputes": 0, "global_scheduler_counter": 20001,
                      "steps": 1, "identity": {"source": "fixed"}}
            report_path.write_text(json.dumps(report))
            self.assertEqual(verified_pair(report_path, checkpoint), report)
            with self.assertRaisesRegex(ValueError, "identity/step"):
                verified_pair(report_path, checkpoint, previous=report)
            report["global_scheduler_counter"] = 20002
            report_path.write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, "controls differ"):
                verified_pair(report_path, checkpoint)
            report["global_scheduler_counter"] = 20001
            report_path.write_text(json.dumps(report))
            manifest_path.write_text("{}")
            with self.assertRaisesRegex(ValueError, "manifest hash differs"):
                verified_pair(report_path, checkpoint)


if __name__ == "__main__":
    unittest.main()
