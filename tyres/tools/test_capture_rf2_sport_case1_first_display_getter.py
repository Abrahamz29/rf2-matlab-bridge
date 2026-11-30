"""Getter force-bracket identity checks for the first display boundary."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import digest
from capture_rf2_sport_case1_first_display_getter import (
    FORCE_BRACKET_BYTES, FORCE_VECTOR_COUNT, decode_earlystep,
    decode_force_boundary, scheduler_transition,
)

FIXTURE = (Path(__file__).resolve().parents[1] / "output" / "reconstruction" /
           "sport225-case1-entry-linked-20261130-1916")


class FirstDisplayPacketTest(unittest.TestCase):
    def fixture(self):
        before = json.loads((FIXTURE / "before.json").read_text(encoding="utf-8"))
        meta = json.loads((FIXTURE / "case1-entry-ranges.json").read_text(encoding="utf-8"))
        raw = bytearray((FIXTURE / "case1-entry.bin").read_bytes())
        struct.pack_into("<I", raw, 4, 998)
        meta.update(kind="case1_first_display", phase="exit", counter=998,
                    step=998, ui_getter_count=len(meta["ui_getter_calls"]),
                    sha256=digest(raw))
        return before, meta, raw

    def test_hash_bound_phase_and_getter_chronology(self):
        before, meta, raw = self.fixture()
        result = decode_earlystep(meta, bytes(raw), before, 998, "exit")
        self.assertEqual(result["counter"], 998)
        self.assertEqual(len(result["ui_getter_calls"]), result["ui_getter_count"])
        changed = copy.deepcopy(meta)
        changed["ui_getter_calls"][-1]["index"] += 1
        with self.assertRaisesRegex(ValueError, "getter chronology"):
            decode_earlystep(changed, raw, before, 998, "exit")

    def test_force_bracket_identifies_one_changed_vector(self):
        before, meta, raw = self.fixture()
        half = FORCE_BRACKET_BYTES // 2
        packet = bytearray(FORCE_BRACKET_BYTES)
        packet[half + 24 * (FORCE_VECTOR_COUNT - 1)] = 1
        event = {"kind": "case1_force_boundary", "event_index": 0,
                 "test_id": 1, "qsa": before["qsa"],
                 "controller": before["controller"], "thread": meta["thread"],
                 "step": 999, "refresh": 0, "return_rva": "0x1234",
                 "in_integration": False, "in_getter": True,
                 "getter_index": 42, "ui_getter_count": 43,
                 "total_bytes": FORCE_BRACKET_BYTES, "sha256": digest(packet)}
        result = decode_force_boundary(event, packet, before, 0, meta["thread"])
        self.assertEqual(result["changed_force_vector_count"], 1)
        self.assertEqual(result["changed_force_vector_ranges"],
                         [[FORCE_VECTOR_COUNT - 1, FORCE_VECTOR_COUNT - 1]])
        tampered = bytearray(packet)
        tampered[0] ^= 1
        with self.assertRaisesRegex(ValueError, "identity/hash"):
            decode_force_boundary(event, tampered, before, 0, meta["thread"])
        invalid = copy.deepcopy(event)
        invalid["in_getter"] = False
        with self.assertRaisesRegex(ValueError, "identity/hash"):
            decode_force_boundary(invalid, packet, before, 0, meta["thread"])

    def test_boundary_state_transition_accepts_294_force_rows(self):
        _, _, raw = self.fixture()
        after = bytearray(raw)
        for i in (0, 98, 11955):
            after[0x2d0 + i * 0xb0] ^= 1
        result = scheduler_transition(raw, after, 999, 42, 44)
        self.assertEqual(result["changed_state_fields"]["stored_force"], 3)
        self.assertEqual(result["changed_state_count"], 3)
        self.assertEqual(result["display_getter_delta"], 2)


if __name__ == "__main__":
    unittest.main()
