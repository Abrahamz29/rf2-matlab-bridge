"""Retained-fixture checks for the Case-1 entry packet decoder.

The fixture below is deliberately synthesized from the native Case-0 start
packet and native Case-0 completion scheduler. It is not a Case-1 observation.
"""
from __future__ import annotations

import json
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import digest
from capture_rf2_sport_case1_entry import decode_case0_success, decode_entry


ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568"


class EntryDecoderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.before = json.loads((NATIVE / "before.json").read_text(encoding="utf-8"))
        original = (NATIVE / "case0_start.bin").read_bytes()
        early = (NATIVE / "early-0.bin").read_bytes()
        early_meta = json.loads((NATIVE / "early-0-ranges.json").read_text(encoding="utf-8"))
        scheduler = next(r for r in early_meta["ranges"] if r["label"] == "scheduler_globals")
        header = bytearray(original[:0x2a0])
        struct.pack_into("<I", header, 0x258, 1)
        struct.pack_into("<3d", header, 0xc8, cls.before["total_mass"] * 40, 0., 0.)
        state_begin = hex(struct.unpack_from("<Q", header, 0x150)[0])
        profile_begin = hex(struct.unpack_from("<Q", header, 0x100)[0])
        globals_ = bytearray(original[0x2a0:0x2d0])
        globals_[:scheduler["size"]] = early[
            scheduler["offset"]:scheduler["offset"] + scheduler["size"]]
        cls.raw = bytes(header) + bytes(globals_) + original[0x2d0:]
        cls.meta = {"kind": "case1_entry", "test_id": 1, "step": 0xffffffff,
                    "thread": 20368, "qsa": cls.before["qsa"],
                    "controller": cls.before["controller"], "state_begin": state_begin,
                    "profile_begin": profile_begin, "force_calls": [],
                    "ui_getter_calls": [],
                    "total_bytes": len(cls.raw), "sha256": digest(cls.raw),
                    "ranges": [
                        {"label": "qsa_header", "address": cls.before["qsa"],
                         "offset": 0, "size": 0x2a0},
                        {"label": "scheduler_globals",
                         "address": hex(int(cls.before["loaded_image_base"], 16) + 0x4d1bfb0),
                         "offset": 0x2a0, "size": 0x30},
                        {"label": "states", "address": state_begin,
                         "offset": 0x2d0, "size": len(cls.raw) - 0x2d0}]}

    def test_synthetic_packet_layout(self) -> None:
        decoded = decode_entry(self.meta, self.raw, self.before)
        self.assertEqual(decoded["force_call_count"], 0)
        self.assertEqual(decoded["scheduler"]["counter"], 20000)

    def test_measured_earlier_completion_counter(self) -> None:
        raw = bytearray(self.raw)
        struct.pack_into("<I", raw, 0x2a0 + 0x18, 18000)
        meta = dict(self.meta, sha256=digest(raw))
        decoded = decode_entry(meta, bytes(raw), self.before)
        self.assertEqual(decoded["scheduler"]["counter"], 18000)
        struct.pack_into("<I", raw, 0x2a0 + 0x18, 17999)
        meta["sha256"] = digest(raw)
        with self.assertRaisesRegex(ValueError, "global scheduler"):
            decode_entry(meta, bytes(raw), self.before)

    def test_case0_success_full_state_packet(self) -> None:
        raw = bytearray(self.raw)
        struct.pack_into("<I", raw, 4, 19999)
        struct.pack_into("<I", raw, 0x258, 0)
        means = struct.unpack_from("<3d", raw, 0x2a0)
        scheduler = {"counter": 20000, "stagnant":
                     struct.unpack_from("<I", raw, 0x2a0 + 0x20)[0],
                     "previous_mean": means[0],
                     "previous_previous_mean": means[1],
                     "reference_mean": means[2]}
        meta = dict(self.meta, kind="case0_success", test_id=0, step=19999,
                    scheduler=scheduler, sha256=digest(raw))
        decoded = decode_case0_success(meta, bytes(raw), self.before)
        self.assertEqual(decoded["completed_steps"], 20000)
        self.assertEqual(decoded["states_sha256"], digest(raw[0x2d0:]))
        raw[0x2d0 + 0x30] ^= 1
        with self.assertRaisesRegex(ValueError, "identity/hash"):
            decode_case0_success(meta, bytes(raw), self.before)

    def test_tampered_force_count(self) -> None:
        meta = dict(self.meta)
        meta["force_calls"] = [{"index": 1, "thread": 20368,
                                "return_rva": "0x9a44c0", "refresh": 0,
                                "pressure": 335425.}]
        with self.assertRaisesRegex(ValueError, "force-call metadata"):
            decode_entry(meta, self.raw, self.before)

    def test_tampered_header_force(self) -> None:
        raw = bytearray(self.raw)
        struct.pack_into("<d", raw, 0xc8, 0.)
        meta = dict(self.meta, sha256=digest(raw))
        with self.assertRaisesRegex(ValueError, "structural condition"):
            decode_entry(meta, bytes(raw), self.before)


if __name__ == "__main__":
    unittest.main()
