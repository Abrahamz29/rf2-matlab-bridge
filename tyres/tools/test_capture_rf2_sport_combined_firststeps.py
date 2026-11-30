"""Synthetic packet gates for the Sport225 case-0 first-step capture."""
from __future__ import annotations

import copy
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from .capture_rf2_qsa_matrix import digest
from .capture_rf2_sport_combined_firststeps import (
    CASE0_PHASES, CASE0_COUNTERS, CASE0_SIZES, decode_case0_stage,
    validate_combined_early,
)
from .capture_rf2_sport_patch_combined_early import EARLY_SIZES
from .test_capture_rf2_sport_patch_combined_early import synthetic_case


def synthetic_stage(index: int):
    phase, counter = CASE0_PHASES[index], CASE0_COUNTERS[index]
    early_meta, early_raw, before = synthetic_case(0)
    header = bytearray(early_raw[:0x2a0])
    header[0] = 1
    header[0x40] = 1
    struct.pack_into("<I", header, 4, counter)
    struct.pack_into("<I", header, 0x258, 0)
    state_offset = EARLY_SIZES[0] + EARLY_SIZES[1]
    state = early_raw[state_offset:state_offset + CASE0_SIZES[2]]
    globals_ = bytearray(0x30)
    struct.pack_into("<I", globals_, 0x18, (0, 0, 1, 3, 4)[index])
    raw = bytes(header) + bytes(globals_) + state
    qsa = int(before["qsa"], 16)
    base = int(before["loaded_image_base"], 16)
    state_begin = early_meta["ranges"][2]["address"]
    profile_begin = early_meta["ranges"][3]["address"]
    addresses = (hex(qsa), hex(base + 0x4d1bfb0), state_begin)
    labels = ("qsa_header", "scheduler_globals", "states")
    ranges = []
    offset = 0
    for label, address, size in zip(labels, addresses, CASE0_SIZES):
        ranges.append({"label": label, "address": address,
                       "offset": offset, "size": size})
        offset += size
    meta = {"kind": "case0_stage", "phase": phase, "counter": counter,
            "test_id": 0, "thread": early_meta["thread"],
            "qsa": before["qsa"], "controller": before["controller"],
            "state_begin": state_begin, "profile_begin": profile_begin,
            "total_bytes": len(raw), "ranges": ranges, "sha256": digest(raw)}
    return meta, raw, before


class FirstStepPacketTests(unittest.TestCase):
    def test_decodes_all_five_epoch_packets(self):
        for i, phase in enumerate(CASE0_PHASES):
            with self.subTest(phase=phase):
                meta, raw, before = synthetic_stage(i)
                observed = decode_case0_stage(meta, raw, before, phase, CASE0_COUNTERS[i])
                self.assertEqual(observed["phase"], phase)
                self.assertEqual(observed["scheduler"]["counter"], (0, 0, 1, 3, 4)[i])

    def test_rejects_wrong_counter_pointer_and_mutated_bytes(self):
        meta, raw, before = synthetic_stage(1)
        with self.assertRaises(ValueError):
            decode_case0_stage(meta, raw, before, CASE0_PHASES[1], 1)
        bad = copy.deepcopy(meta)
        bad["ranges"][2]["address"] = "0x10000"
        with self.assertRaises(ValueError):
            decode_case0_stage(bad, raw, before, CASE0_PHASES[1], 0)
        modified = bytearray(raw)
        modified[-1] ^= 1
        with self.assertRaises(ValueError):
            decode_case0_stage(meta, bytes(modified), before, CASE0_PHASES[1], 0)

    def _directory(self, folder: Path, *, mutate_scheduled=False, wrong_global=False):
        before = None
        for i, phase in enumerate(CASE0_PHASES):
            meta, raw, before = synthetic_stage(i)
            if i == 2 and mutate_scheduled:
                changed = bytearray(raw)
                changed[-1] ^= 1
                raw = bytes(changed)
                meta["sha256"] = digest(raw)
            if i == 4 and wrong_global:
                changed = bytearray(raw)
                struct.pack_into("<I", changed, 0x2a0 + 0x18, 5)
                raw = bytes(changed)
                meta["sha256"] = digest(raw)
            (folder / f"{phase}.bin").write_bytes(raw)
            (folder / f"{phase}-ranges.json").write_text(json.dumps(meta), encoding="utf-8")
        for case in (0, 1, 2):
            meta, raw, _ = synthetic_case(case)
            (folder / f"early-{case}.bin").write_bytes(raw)
            (folder / f"early-{case}-ranges.json").write_text(json.dumps(meta), encoding="utf-8")
        return before

    def test_accepts_firststep_chronology_with_early_cases(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            before = self._directory(folder)
            with patch("tyres.tools.capture_rf2_sport_combined_firststeps.validate_patch",
                       return_value={"identity": {"thread": 1}}):
                observed = validate_combined_early(folder, before)
            self.assertEqual(len(observed["case0_firststeps"]), 5)
            self.assertEqual(len(observed["early_structural"]), 3)

    def test_rejects_scheduler_state_mutation_and_wrong_counter(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            before = self._directory(folder, mutate_scheduled=True)
            with patch("tyres.tools.capture_rf2_sport_combined_firststeps.validate_patch",
                       return_value={"identity": {"thread": 1}}):
                with self.assertRaises(ValueError):
                    validate_combined_early(folder, before)
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            before = self._directory(folder, wrong_global=True)
            with patch("tyres.tools.capture_rf2_sport_combined_firststeps.validate_patch",
                       return_value={"identity": {"thread": 1}}):
                with self.assertRaises(ValueError):
                    validate_combined_early(folder, before)


if __name__ == "__main__":
    unittest.main()
