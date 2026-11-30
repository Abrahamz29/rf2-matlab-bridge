"""Offline identity gates for the one-point native matrix recorder."""
import unittest
from pathlib import Path

from tyres.tools.capture_rf2_qsa_matrix_probe import (
    ORIGINAL, PROBE_SHA, config, validate_idle, validate_probe,
)


PROBE = (Path(__file__).resolve().parents[1] / "scenarios" /
         "qsa_matrix_validation" / "r1_210k_348k_0omega.tgm")


class ProbeCaptureTests(unittest.TestCase):
    def test_exact_generated_probe(self):
        if not ORIGINAL.exists() or not PROBE.exists():
            self.skipTest("Ignored original or diagnostic source unavailable")
        validate_probe(PROBE)
        self.assertEqual(PROBE_SHA, "8b642f6b8db4c43ab1095771b571314d1a0be33559ec11e15da544ef67456347")

    def test_config_follows_validated_profile(self):
        before = {"loaded_image_base": "0x100000000", "qsa": "0x200000000",
                  "controller": "0x300000000", "profile": [{"outer": [1.0, 2.0, 3.0]}] * 69}
        result = config(before)
        self.assertEqual(result["structural_test_limit"], 5)
        self.assertEqual((result["nodes"], result["layers"], result["sections"]),
                         (69, 2, 210))
        self.assertEqual(result["expected_axes"], [210000.0, 348.15, 0.0])
        self.assertEqual(len(result["outer_profile"]), 69)

    def test_rejects_nonvirgin_snapshot(self):
        with self.assertRaises(ValueError):
            validate_idle({"pid": 99}, 99)


if __name__ == "__main__":
    unittest.main()
