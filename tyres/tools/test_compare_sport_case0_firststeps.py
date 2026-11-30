"""Bitwise and epoch checks for the future native case-0 comparator."""
from __future__ import annotations

import struct
import json
from pathlib import Path
import tempfile
import unittest

from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.reconstruction.qsa_step import StepState
from tyres.tools.compare_sport_case0_firststeps import (
    COUNT, STATE_OFFSET, STATE_STRIDE, _partial_validate, _phase,
)
from tyres.tools.test_capture_rf2_sport_combined_firststeps import synthetic_stage
from tyres.tools.capture_rf2_sport_combined_firststeps import CASE0_PHASES


class CaseZeroComparatorTests(unittest.TestCase):
    def _packet(self):
        raw = bytearray(STATE_OFFSET + COUNT * STATE_STRIDE)
        struct.pack_into("<I", raw, 4, 0)
        struct.pack_into("<d", raw, 0x18, 1.)
        struct.pack_into("<d", raw, 0x28, .99)
        struct.pack_into("<d", raw, 0x88, -2.)
        struct.pack_into("<3d", raw, 0x2a0, 20., 10., 20.)
        struct.pack_into("<I", raw, 0x2a0 + 0x18, 4)
        for i in range(COUNT):
            struct.pack_into("<d", raw, STATE_OFFSET + i * STATE_STRIDE + 0x48, 1.)
        return raw

    def test_boundary_uses_exact_state_offsets_and_globals(self):
        raw = self._packet()
        zero = ((0., 0., 0.),) * COUNT
        state = StepState(zero, zero, zero, (1.,) * COUNT, (), 1., 0,
                          .99, -2., (0., 0.), -1.)
        history = AdaptiveHistory(4, 20., 10., 20., 0)
        result = _phase(bytes(raw), state, history, zero[:98])
        for field in ("positions", "velocities", "forces", "masses",
                      "active_previous_forces"):
            self.assertEqual(result[field]["exact"], result[field]["components"])
        self.assertTrue(all(x["exact"] for x in result["scheduler"].values()))

    def test_signed_zero_is_not_bitwise_equal(self):
        raw = self._packet()
        struct.pack_into("<d", raw, STATE_OFFSET + 0x30, -0.)
        zero = ((0., 0., 0.),) * COUNT
        state = StepState(zero, zero, zero, (1.,) * COUNT, (), 1., 0,
                          .99, -2., (0., 0.), -1.)
        history = AdaptiveHistory(4, 20., 10., 20., 0)
        result = _phase(bytes(raw), state, history, None)
        self.assertEqual(result["positions"]["exact"], COUNT * 3 - 1)
        self.assertEqual(result["positions"]["first_mismatch"]["node"], 0)

    def test_partial_capture_accepts_five_atomic_packets(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for index, phase in enumerate(CASE0_PHASES):
                metadata, raw, before = synthetic_stage(index)
                (folder / f"{phase}-ranges.json").write_text(
                    json.dumps(metadata), encoding="utf-8")
                (folder / f"{phase}.bin").write_bytes(raw)
            self.assertEqual(len(_partial_validate(folder, before)["case0_firststeps"]), 5)


if __name__ == "__main__":
    unittest.main()
