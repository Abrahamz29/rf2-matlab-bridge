"""Regression against retained independent first-Fy native captures, when present."""
from pathlib import Path
import sys
import unittest

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
from audit_fy_native_anchor_angles import _binary_equal, replay

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "tyres/output/reconstruction"


class NativeAnchorAngleAuditTests(unittest.TestCase):
    def test_binary_comparison_keeps_signed_zero_distinct(self):
        self.assertFalse(_binary_equal(0.0, -0.0))

    def test_retained_first_step_cross_run(self):
        stage = OUTPUT / "r1-native-fy-bulk-seed-20261130"
        angles = OUTPUT / "r1-native-fy-anchor-angles-20261130"
        virgin = OUTPUT / "r1-native-fy-divergence-virgin-20261130"
        if not all((folder / "manifest.json").exists() for folder in (stage, angles, virgin)):
            self.skipTest("Ignored raw native captures are unavailable")
        report = replay(stage, angles, virgin)
        self.assertEqual(report["baseline"]["exact_components"], 86916)
        self.assertEqual(report["captured_angles"]["exact_components"], 86940)
        self.assertEqual(report["captured_angles"]["max_norm"], 0.0)
        self.assertEqual(report["first_step_integration"]["exact_binary64_components"],
                         {"force": 86940, "velocity": 86940, "position": 86940})


if __name__ == "__main__":
    unittest.main()
