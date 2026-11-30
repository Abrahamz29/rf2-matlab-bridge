"""Real-packet integration check for the bounded MID volume candidate."""
from __future__ import annotations

import struct
import unittest

from tyres.tools.audit_sport_mid_volume_header import audit


class SportMidVolumeHeaderTests(unittest.TestCase):
    def test_mid_candidate_from_retained_packets(self):
        report = audit()
        self.assertEqual(report["mid_axes"], (234100.0, 353.15, 0.0))
        self.assertEqual(report["native_pre_patch_header9_11"], (0.0, 0.0, 0.0))
        self.assertEqual(report["observed_native_final_patch_r_fields"], 1)
        self.assertEqual(
            tuple(struct.pack("<d", v).hex() for v in report["source_candidate_header9_11"]),
            ("b6b514026cdc4ebe", "d39419f25f628abd", "334cbdb529e185bc"),
        )


if __name__ == "__main__":
    unittest.main()
