"""Synthetic ordering and single-hook checks for combined Sport recorder."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tyres.tools.capture_rf2_sport_patch_combined import PHASES, validate_combined


class CombinedTests(unittest.TestCase):
    def test_one_automated_hook(self):
        path = Path(__file__).with_name("capture_rf2_sport_patch_combined.js")
        js = path.read_text(encoding="utf-8")
        self.assertEqual(js.count("Interceptor.attach(base.add(0x99f260)"), 1)
        self.assertIn("scheduler_complete", js)
        self.assertIn("kind:'success'", js)

    def test_same_invocation_allocation(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            meta = {"thread": 7, "state_begin": "0x20000",
                    "profile_begin": "0x30000"}
            for phase in PHASES:
                (folder / f"{phase}-ranges.json").write_text(json.dumps(meta))
            (folder / "success-ranges.json").write_text(json.dumps(meta))
            (folder / "success.bin").write_bytes(b"x")
            with patch("tyres.tools.capture_rf2_sport_patch_combined.packet",
                       side_effect=lambda folder, phase, counter, before:
                       {"phase": phase, "counter": counter}), patch(
                       "tyres.tools.capture_rf2_sport_patch_combined.decode_success",
                       return_value={"step": 99}):
                self.assertEqual(validate_combined(folder, {})["success"]["step"], 99)
                bad = dict(meta, thread=8)
                (folder / "success-ranges.json").write_text(json.dumps(bad))
                with self.assertRaisesRegex(ValueError, "allocation"):
                    validate_combined(folder, {})


if __name__ == "__main__":
    unittest.main()
