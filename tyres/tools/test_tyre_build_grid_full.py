"""Exercise the Windows status replacement failure independently of MATLAB."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tyres.tools import tyre_build_grid_full as full


class UltraProgressTest(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "full.json"
        self.report = {"status": "patch_partial"}

    def blocked_replace(self):
        error = PermissionError(13, "blocked replacement", str(self.path.with_suffix(".progress.tmp")))
        error.winerror = 5
        error.filename2 = str(self.path.with_suffix(".progress.json"))
        return error

    def test_retry_replaces_status_after_release(self):
        original = full.live_grid_progress
        attempts = 0

        def publish(path, report):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise self.blocked_replace()
            original(path, report)

        with patch.object(full, "live_grid_progress", side_effect=publish) as write:
            full._ultra_live_progress(self.path, self.report)
            self.assertEqual(write.call_count, 2)

        self.assertIn("patch_partial", self.path.with_suffix(".progress.json").read_text())

    def test_unavailable_optional_status_does_not_fail_build(self):
        with patch.object(full, "live_grid_progress", side_effect=self.blocked_replace()) as write:
            full._ultra_live_progress(self.path, self.report)
            self.assertEqual(write.call_count, 4)

    def test_write_failures_outside_status_replacement_propagate(self):
        error = self.blocked_replace()
        error.filename2 = None
        with patch.object(full, "live_grid_progress", side_effect=error):
            with self.assertRaises(PermissionError):
                full._ultra_live_progress(self.path, self.report)
