"""Offline selection and packet-bound checks for the opt-in recorder."""
from pathlib import Path
import unittest

from tyres.tools import capture_rf2_fy_bulk_hotspots as hot
from tyres.reconstruction.qsa_initialization import bulk_cells


class HotspotCaptureTest(unittest.TestCase):
    def test_all_and_only_adjacent_cells_are_selected(self):
        nodes = set(hot.MISMATCH_NODES)
        topology = bulk_cells(profile_count=69, section_count=210, layer_count=2)
        expected = tuple(i for i, cell in enumerate(topology) if nodes.intersection(cell))
        self.assertEqual(hot.HOTSPOT_INDICES, expected)
        self.assertEqual(len(expected), 88)
        self.assertFalse(set(expected).intersection(hot.seed.CELL_INDICES))

    def test_packet_limit_and_decoder_state_restore(self):
        packet = 0x2a0 + hot.STATE_COUNT * 0xb0 + 8 + 69 * 0x2d0 + len(hot.HOTSPOT_INDICES) * hot.seed.CELL_STRIDE
        self.assertLess(packet, hot.MAX_PACKET)
        original = hot.seed.CELL_INDICES, hot.seed.MAX_PACKET
        with self.assertRaisesRegex(RuntimeError, "sentinel"):
            with hot.hotspot_decode():
                self.assertEqual(hot.seed.CELL_INDICES, hot.HOTSPOT_INDICES)
                self.assertEqual(hot.seed.MAX_PACKET, hot.MAX_PACKET)
                raise RuntimeError("sentinel")
        self.assertEqual((hot.seed.CELL_INDICES, hot.seed.MAX_PACKET), original)
        paths = (Path(hot.__file__).with_suffix(".js"),
                 Path(hot.__file__).with_name("capture_rf2_fy_bulk_hotspots_bridge.mjs"))
        for path in paths:
            self.assertIn("5500000", path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
