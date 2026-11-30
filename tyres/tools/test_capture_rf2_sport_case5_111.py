"""Offline checks for the bounded Sport225 Case-5 step-107 bracket recorder."""

import json
from pathlib import Path
import unittest

from tyres.tools.capture_rf2_sport_case5_111 import (
    COUNTERS, PHASES, _validate_rotation_packet, validate_pair,
)


FIXTURE = (Path(__file__).resolve().parents[1] / "output" / "reconstruction" /
           "sport225-case5-counter127-native-20261130")


class Counter111CaptureTest(unittest.TestCase):
    def test_selected_order_and_bounded_hook(self):
        self.assertEqual(COUNTERS, (97, 99, 103, 107, 112))
        self.assertEqual(PHASES[0], "counter97_exit")
        self.assertEqual(PHASES[-1], "counter112_scheduled")
        script = Path(__file__).with_name("capture_rf2_sport_case5_111.js").read_text(encoding="utf-8")
        bridge = Path(__file__).with_name("capture_rf2_sport_case5_111_bridge.mjs").read_text(encoding="utf-8")
        self.assertIn("'97,99,103,107,112'", script)
        self.assertIn("steps_seen!==113", bridge)

    @unittest.skipUnless((FIXTURE / "before.json").exists(), "retained native fixture absent")
    def test_available_native_boundary_packets(self):
        before = json.loads((FIXTURE / "before.json").read_text(encoding="utf-8"))
        for counter in (97, 112):
            with self.subTest(counter=counter):
                pair = validate_pair(FIXTURE, before, counter)
                self.assertEqual(pair["counter"], counter)
                self.assertEqual(len(pair["rotations"]), 2)
                self.assertEqual(len(pair["rotations"][0]), 12)

    @unittest.skipUnless((FIXTURE / "before.json").exists(), "retained native fixture absent")
    def test_rotation_byte_tamper_rejected(self):
        before = json.loads((FIXTURE / "before.json").read_text(encoding="utf-8"))
        phase = "counter112_exit"
        name = f"{phase}_rot-00"
        meta = json.loads((FIXTURE / f"{name}-ranges.json").read_text(encoding="utf-8"))
        raw = (FIXTURE / f"{name}.bin").read_bytes()
        stage = json.loads((FIXTURE / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        _validate_rotation_packet(meta, raw, phase=phase, counter=112, chunk=0,
                                  stage=stage, before=before)
        changed = bytearray(raw)
        changed[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "identity/shape"):
            _validate_rotation_packet(meta, bytes(changed), phase=phase,
                                      counter=112, chunk=0, stage=stage, before=before)


if __name__ == "__main__":
    unittest.main()
