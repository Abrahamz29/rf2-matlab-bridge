"""Focused vector-offset and retained counter-32 parity checks."""
from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import struct
import unittest

from tyres.tools.compare_sport_case5_midpoints import (
    ROOT, STATE_COUNT, STATE_OFFSET, _first_field, _phase, _vector_comparison,
)
from tyres.tools.compare_sport_case5_start_to512 import _start
from tyres.tools.compare_sport_step512_to538 import _controls
from tyres.tools.qsa_replay_checkpoint import load, source_digest
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.tgm_input import load_tgm

CAPTURE = ROOT / "tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568"
SOURCE32 = ROOT / "tyres/output/reconstruction/sport225-case5-source-counter32-current-20261130"
START = ROOT / "tyres/output/reconstruction/sport225-patch-step-20261130-41896"
TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"


class MidpointVectorTest(unittest.TestCase):
    def test_current_and_previous_force_offsets_are_distinct(self):
        raw = bytearray(STATE_OFFSET + STATE_COUNT * 0xb0)
        struct.pack_into("<d", raw, STATE_OFFSET, 1.25)
        struct.pack_into("<d", raw, STATE_OFFSET + 0x98, 9.5)
        source = ((0., 0., 0.),) * STATE_COUNT
        current = _vector_comparison(source, raw, 0)
        previous = _vector_comparison(source, raw, 0x98)
        self.assertEqual(current["exact"], STATE_COUNT * 3 - 1)
        self.assertEqual(previous["exact"], STATE_COUNT * 3 - 1)
        self.assertEqual(current["first_mismatch"]["native"], 1.25)
        self.assertEqual(previous["first_mismatch"]["native"], 9.5)

    def test_first_field_prefers_state_vector(self):
        row = {"vectors": {"current_force": {"exact": 2, "components": 3}},
               "scalars": {"ramp": {"exact": False}}}
        self.assertEqual(_first_field(row), "current_force")


@unittest.skipUnless(all(path.exists() for path in (CAPTURE, SOURCE32, START, TGM)),
                     "Retained Sport225 counter-32 fixtures required")
class RetainedCounter32Test(unittest.TestCase):
    def test_current_source_checkpoint_matches_same_invocation_native(self):
        _, _, phases = _start(START)
        before = json.loads((START / "before.json").read_text(encoding="utf-8"))
        controls = _controls(phases["step_entry"]["qsa_header"], before)
        controls["step_counter"] = 0xffffffff
        prepared = prepare_source_state(load_tgm(TGM).require_valid(), controls)
        template = replace(prepared.state, forces=((0., 0., 0.),) * STATE_COUNT)
        manifest = json.loads((SOURCE32 / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["provenance"]["replay_source_sha256"], source_digest(ROOT))
        state, history, _, _ = load(SOURCE32, template,
                                    expected_provenance=manifest["provenance"])
        row = _phase(CAPTURE, 32, "scheduled", state, history)
        self.assertTrue(row["exact"])
        self.assertNotIn("previous_force", row["vectors"])
        for name in ("position", "velocity", "current_force"):
            self.assertEqual(row["vectors"][name]["exact"], STATE_COUNT * 3)


if __name__ == "__main__":
    unittest.main()
