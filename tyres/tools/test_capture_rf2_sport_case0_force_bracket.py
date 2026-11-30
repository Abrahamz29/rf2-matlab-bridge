"""Synthetic packet gate checks for the first Sport225 force bracket."""
from __future__ import annotations

import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from tyres.tools.capture_rf2_sport_case0_force_bracket import (
    AXES, LABELS, PACKET_BYTES, PHASES, PROFILE_BYTES, SIZES, STATE_BYTES,
    _decode, digest, validate_capture,
)


class ForceBracketTest(unittest.TestCase):
    def setUp(self):
        self.before = {"qsa": "0x100000", "controller": "0x200000",
                       "loaded_image_base": "0x140000000", "total_mass": 11.311250722447982,
                       "profile": [{"outer": [0., 0., 0.]} for _ in range(49)]}

    def packet(self, phase: str, force_x: float = 0., velocity_x: float = 0.):
        qsa, state, profile = 0x100000, 0x300000, 0x600000
        header = bytearray(SIZES[0]); header[0] = header[0x40] = 1
        struct.pack_into("<II", header, 0x118, 2, 122)
        struct.pack_into("<QQ", header, 0x150, state, state + STATE_BYTES)
        struct.pack_into("<QQ", header, 0x100, profile, profile + PROFILE_BYTES)
        pressure = AXES["GaugePressure"] + 101325.
        struct.pack_into("<d", header, 0x48, pressure)
        struct.pack_into("<d", header, 0x60, AXES["CarcassTemperature"])
        states = bytearray(STATE_BYTES)
        struct.pack_into("<d", states, 0, force_x)
        struct.pack_into("<d", states, 0x18, velocity_x)
        entries = (header, bytes(SIZES[1]), states,
                   struct.pack("<d", self.before["total_mass"]), bytes(PROFILE_BYTES))
        raw = b"".join(entries)
        addresses = (qsa, 0x140000000 + 0x4D1BFB0, state, qsa + 0xA88, profile)
        offset = 0
        ranges = []
        for label, size, address in zip(LABELS, SIZES, addresses):
            ranges.append({"label": label, "size": size, "offset": offset,
                           "address": hex(address)})
            offset += size
        self.assertEqual(len(raw), PACKET_BYTES)
        meta = {"kind": "force_stage", "phase": phase, "test_id": 0,
                "counter": 0, "qsa": self.before["qsa"],
                "controller": self.before["controller"],
                "loaded_image_base": self.before["loaded_image_base"],
                "thread": 17, "return_rva": "0x9a3ed6", "refresh": 1,
                "total_bytes": len(raw), "sha256": digest(raw),
                "state_begin": hex(state), "profile_begin": hex(profile),
                "pressure_low64": struct.pack("<d", pressure).hex(),
                "ranges": ranges}
        return meta, raw

    def test_packet_gate_and_register_bits(self):
        meta, raw = self.packet("pre")
        self.assertEqual(_decode(meta, raw, self.before, "pre")["pressure_pa"],
                         AXES["GaugePressure"] + 101325.)
        bad = dict(meta, pressure_low64="00" * 8)
        with self.assertRaisesRegex(ValueError, "pressure"):
            _decode(bad, raw, self.before, "pre")
        with self.assertRaisesRegex(ValueError, "identity/hash"):
            _decode(meta, raw[:-1] + b"x", self.before, "pre")

    def test_continuity_and_motion_gate(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            for phase, force in zip(PHASES, (1., 2.)):
                meta, raw = self.packet(phase, force)
                (folder / f"{phase}.bin").write_bytes(raw)
                (folder / f"{phase}-ranges.json").write_text(json.dumps(meta))
            (folder / "completion.json").write_text(json.dumps({
                "kind": "complete", "test_id": 0,
                "qsa": self.before["qsa"], "thread": 17}))
            self.assertEqual(validate_capture(folder, self.before)["changed_force_rows"], 1)
            meta, raw = self.packet("post", 2., 0.1)
            (folder / "post.bin").write_bytes(raw)
            (folder / "post-ranges.json").write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, "motion/mass"):
                validate_capture(folder, self.before)


if __name__ == "__main__":
    unittest.main()
