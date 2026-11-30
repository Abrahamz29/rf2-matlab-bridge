"""Compare the diagnostic CRT transcription with two native angle captures."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import unittest

from tyres.reconstruction.qsa_native_crt_trig import sin_cos
from tyres.tools.verify_runtime_angle_table import (
    CAPTURES, INV_72_VA, PE, TABLE_OFFSET, TWO_PI_VA, pe_double,
)


ROOT = Path(__file__).resolve().parents[2]
FY = ROOT / "tyres/output/reconstruction/r1-native-fy-anchor-angles-20261130"
FY_OBSERVATION_SHA = "5aff9b864abbe4b8b8d39bd9218ab164f9c2509a089e6d98cdca914422f6669d"
RUNTIME_INPUT_SHA = "3df539765c973ebeabb67d0ae659c2392e012ed834f34ce19eacd890e494117a"


class NativeCrtTrigTests(unittest.TestCase):
    def test_first_fy_210_native_pairs(self):
        raw = (FY / "observation.json").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), FY_OBSERVATION_SHA)
        observation = json.loads(raw)
        self.assertEqual(observation["candidate_sites"], [0])
        pairs = observation["candidate_210_pairs"][0]["pairs"]
        self.assertEqual(len(pairs), 210)
        for section, row in enumerate(pairs):
            with self.subTest(section=section):
                self.assertEqual(row["section"], section)
                angle = struct.unpack("<d", bytes.fromhex(row["input_le64"]))[0]
                native = (bytes.fromhex(row["sin_le64"]), bytes.fromhex(row["cos_le64"]))
                predicted = tuple(struct.pack("<d", x) for x in sin_cos(angle))
                self.assertEqual(predicted, native)

    def test_independent_runtime_72_native_pairs(self):
        raw = CAPTURES[0].read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), RUNTIME_INPUT_SHA)
        pe = PE.read_bytes()
        two_pi = pe_double(pe, TWO_PI_VA)
        inverse_72 = pe_double(pe, INV_72_VA)
        for section in range(72):
            with self.subTest(section=section):
                angle = (float(section) * two_pi) * inverse_72
                native = raw[TABLE_OFFSET + section * 48:TABLE_OFFSET + section * 48 + 16]
                self.assertEqual(struct.pack("<dd", *sin_cos(angle)), native)

    def test_domain_rejects_unchecked_angles(self):
        for value in (-0.001, float("nan"), float("inf"), 6.283185307179586):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    sin_cos(value)


if __name__ == "__main__":
    unittest.main()
