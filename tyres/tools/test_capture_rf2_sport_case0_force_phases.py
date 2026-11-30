"""Synthetic admission tests; never attach to tTool."""
from __future__ import annotations

import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import digest
from capture_rf2_sport_case0_force_phases import (
    AXES, PACKET_BYTES, PHASES, ROWS_PER_SECTOR, SECTORS,
    decode_stage, validate_capture,
)


class ForcePhaseTests(unittest.TestCase):
    def setUp(self):
        self.before = {"qsa": "0x200000", "controller": "0x100000",
                       "loaded_image_base": "0x140000000"}

    def packet(self, phase, value):
        raw = bytearray(PACKET_BYTES)
        struct.pack_into("<3d", raw, 0, value, 2.0, 3.0)
        meta = {"kind": "force_stage", "phase": phase, "test_id": 0, "counter": 0,
                "qsa": self.before["qsa"], "controller": self.before["controller"],
                "loaded_image_base": self.before["loaded_image_base"],
                "thread": 7, "return_rva": "0x9a3ed6", "refresh": 1,
                "sectors": list(SECTORS), "rows_per_sector": ROWS_PER_SECTOR,
                "total_bytes": PACKET_BYTES, "state_begin": "0x300000",
                "profile_begin": "0x400000", "pressure_low64": struct.pack(
                    "<d", AXES["GaugePressure"] + 101325.).hex(),
                "sha256": digest(raw)}
        return meta, bytes(raw)

    def test_accepts_bounded_phases(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            for phase, value in zip(PHASES, (1.0, 4.0, 5.0)):
                meta, raw = self.packet(phase, value)
                (folder / f"{phase}-ranges.json").write_text(json.dumps(meta))
                (folder / f"{phase}.bin").write_bytes(raw)
            (folder / "completion.json").write_text(json.dumps({
                "kind": "complete", "test_id": 0, "qsa": self.before["qsa"],
                "thread": 7, "phases": list(PHASES)}))
            result = validate_capture(folder, self.before)
            self.assertEqual(result["changed_force_rows"], [1, 1])
            self.assertEqual([p["node0_xyz_n"][0] for p in result["phases"]],
                             [1.0, 4.0, 5.0])

    def test_rejects_modified_packet_and_identity(self):
        meta, raw = self.packet("entry", 1.0)
        with self.assertRaisesRegex(ValueError, "identity/hash"):
            decode_stage(meta, raw[:-1], self.before, "entry")
        meta["sectors"] = [0, 1, 120]
        with self.assertRaisesRegex(ValueError, "identity/hash"):
            decode_stage(meta, raw, self.before, "entry")


if __name__ == "__main__":
    unittest.main()
