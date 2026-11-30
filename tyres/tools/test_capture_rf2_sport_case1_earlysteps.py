"""Packet integrity checks against a retained linked Case-1 entry fixture."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_qsa_matrix import digest
from capture_rf2_sport_case1_earlysteps import (
    STATE_COUNT, decode_earlystep, scheduler_transition,
)

FIXTURE = (Path(__file__).resolve().parents[1] / "output" / "reconstruction" /
           "sport225-case1-entry-linked-20261130-1916")


class EarlyStepPacketTest(unittest.TestCase):
    def packet(self):
        before = json.loads((FIXTURE / "before.json").read_text(encoding="utf-8"))
        meta = json.loads((FIXTURE / "case1-entry-ranges.json").read_text(encoding="utf-8"))
        raw = bytearray((FIXTURE / "case1-entry.bin").read_bytes())
        counter = 0
        struct.pack_into("<I", raw, 4, counter)
        meta.update(kind="case1_earlystep", phase="exit", counter=counter,
                    step=counter, ui_getter_count=len(meta["ui_getter_calls"]),
                    sha256=digest(raw))
        return before, meta, raw

    def test_hash_bound_packet_decodes_vectors_and_scheduler(self):
        before, meta, raw = self.packet()
        row = decode_earlystep(meta, bytes(raw), before, 0, "exit")
        self.assertEqual(row["counter"], 0)
        self.assertEqual(set(row["vectors_sha256"]),
                         {"stored_force", "velocity", "position", "previous_force"})
        self.assertGreaterEqual(row["max_speed_all_m_per_s"]["norm"],
                                row["max_speed_active_m_per_s"]["norm"])
        self.assertGreaterEqual(row["max_stored_force_all_n"]["norm"],
                                row["max_stored_force_active_n"]["norm"])
        self.assertGreater(row["computed_convergence"]["threshold_n"], 0)

    def test_rejects_modified_state_and_wrong_phase(self):
        before, meta, raw = self.packet()
        tampered = bytearray(raw)
        tampered[0x2d0 + 0x18] ^= 1
        with self.assertRaisesRegex(ValueError, "identity/hash"):
            decode_earlystep(meta, tampered, before, 0, "exit")
        with self.assertRaisesRegex(ValueError, "identity/hash"):
            decode_earlystep(meta, raw, before, 0, "scheduled")

    def test_rejects_wrong_structural_axis_even_with_matching_hash(self):
        before, meta, raw = self.packet()
        changed = bytearray(raw)
        struct.pack_into("<d", changed, 0x68, 1.0)
        meta = copy.deepcopy(meta)
        meta["sha256"] = digest(changed)
        with self.assertRaisesRegex(ValueError, "structural condition"):
            decode_earlystep(meta, changed, before, 0, "exit")

    def test_scheduler_transition_reports_changed_fields(self):
        _, _, raw = self.packet()
        changed = bytearray(raw)
        for i in (0, 98, STATE_COUNT - 1):
            changed[0x2d0 + i * 0xb0] ^= 1
        row = scheduler_transition(raw, changed, 0, 50, 52)
        self.assertEqual(row["changed_state_count"], 3)
        self.assertEqual(row["changed_state_fields"]["stored_force"], 3)
        self.assertEqual(row["display_getter_delta"], 2)
        self.assertEqual(scheduler_transition(raw, raw, 1, 52, 52)
                         ["changed_state_count"], 0)
        changed[0x2d0 + 0x18] ^= 1
        self.assertEqual(scheduler_transition(raw, changed, 0, 50, 52)
                         ["changed_state_fields"]["velocity"], 1)


if __name__ == "__main__":
    unittest.main()
