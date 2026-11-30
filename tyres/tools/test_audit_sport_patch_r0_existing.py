"""Real retained native PatchR[0] and packet-identity checks."""
from __future__ import annotations

from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.tools.audit_sport_patch_r0_existing import CAPTURE, audit


@unittest.skipUnless(CAPTURE.is_dir(), "Retained Sport225 Patch packet unavailable")
class RetainedPatchR0Test(unittest.TestCase):
    def test_final_native_r0_matches_source_at_odd_node_midpoint(self):
        result = audit()
        self.assertEqual(result["center_indices"], (24, 24))
        self.assertEqual((result["observed_final_r_fields"],
                          result["total_final_r_fields"]), (1, 16))
        self.assertTrue(result["r0_binary64_exact"])
        self.assertEqual(struct.pack("<d", result["native_r0"]),
                         struct.pack("<d", -4.659557250670568e-09))

    def test_packet_bit_change_breaks_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in ("before.json", "patch-ranges.json", "manifest.json",
                         "observation.json", "patch.bin"):
                shutil.copy2(CAPTURE / name, folder / name)
            packet = bytearray((folder / "patch.bin").read_bytes())
            packet[64 + 0x20] ^= 1
            (folder / "patch.bin").write_bytes(packet)
            with self.assertRaisesRegex(ValueError, "digest"):
                audit(folder)


if __name__ == "__main__":
    unittest.main()
