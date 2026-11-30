"""Counter-127 recorder checks against retained case-5 packets when present."""
import json
from pathlib import Path
import unittest

from tyres.tools.capture_rf2_sport_case5_127 import (
    COUNTERS, PHASES, _validate_rotation_packet, validate_pair,
)


FIXTURE = (Path(__file__).resolve().parents[1] / "output" / "reconstruction" /
           "sport225-case5-narrow-20261130-pid61028")


class Counter127CaptureTest(unittest.TestCase):
    def test_selected_order(self):
        self.assertEqual(COUNTERS, (97, 112, 127, 128))
        self.assertEqual(PHASES[0], "counter97_exit")
        self.assertEqual(PHASES[-1], "counter128_scheduled")

    @unittest.skipUnless((FIXTURE / "before.json").exists(), "retained native fixture absent")
    def test_known_native_anchor_and_target_packets(self):
        before = json.loads((FIXTURE / "before.json").read_text(encoding="utf-8"))
        for counter in (97, 128):
            with self.subTest(counter=counter):
                pair = validate_pair(FIXTURE, before, counter)
                self.assertEqual(pair["counter"], counter)
                self.assertEqual(len(pair["phases"]), 2)
                self.assertEqual(len(pair["rotations"]), 2)

    @unittest.skipUnless((FIXTURE / "before.json").exists(), "retained native fixture absent")
    def test_rotation_byte_tamper_rejected(self):
        before = json.loads((FIXTURE / "before.json").read_text(encoding="utf-8"))
        phase = "counter97_exit"
        name = f"{phase}_rot-00"
        meta = json.loads((FIXTURE / f"{name}-ranges.json").read_text(encoding="utf-8"))
        raw = (FIXTURE / f"{name}.bin").read_bytes()
        stage = json.loads((FIXTURE / f"{phase}-ranges.json").read_text(encoding="utf-8"))
        _validate_rotation_packet(meta, raw, phase=phase, counter=97, chunk=0,
                                  stage=stage, before=before)
        changed = bytearray(raw)
        changed[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "identity/shape"):
            _validate_rotation_packet(meta, bytes(changed), phase=phase,
                                      counter=97, chunk=0, stage=stage, before=before)


if __name__ == "__main__":
    unittest.main()
