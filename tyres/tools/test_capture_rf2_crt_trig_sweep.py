"""Offline gates for the opt-in native CRT output sweep."""
from __future__ import annotations

import hashlib
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_crt_trig_sweep import (
    ANALYSIS_PE_SHA, FUNCTIONS, MAX_ANGLES, PROLOGUE, bits,
    test_angles as sweep_angles, validate,
)
from tyres.reconstruction.qsa_native_crt_trig import sin_cos


class NativeCrtSweepTests(unittest.TestCase):
    def test_fixed_angle_domain_and_bound(self):
        inputs = sweep_angles()
        self.assertEqual(len(inputs), len(set(inputs)))
        self.assertLessEqual(len(inputs), MAX_ANGLES)
        self.assertEqual(inputs[0], bits(0.0))
        self.assertEqual(inputs, sweep_angles())

    def test_schema_rejects_order_and_digest_equivalent_result_change(self):
        inputs = sweep_angles()[:2]
        rows = []
        for raw in inputs:
            angle = struct.unpack("<d", bytes.fromhex(raw))[0]
            sine, cosine = sin_cos(angle)
            rows.append({"input_le64": raw, "sin_le64": bits(sine), "cos_le64": bits(cosine)})
        trace = {"kind": "crt_trig_sweep", "qsa": "0x1234", "pairs": rows}
        summary = validate(trace, {"qsa": "0x1234"}, inputs)
        self.assertEqual(summary["exact_binary64"], 4)
        trace["pairs"] = rows[::-1]
        with self.assertRaisesRegex(ValueError, "input order"):
            validate(trace, {"qsa": "0x1234"}, inputs)

    def test_exact_function_bytes_in_retained_unpacked_image(self):
        image = Path(__file__).resolve().parents[1] / "output/reconstruction/modmode-runtime/modmode.analysis.pe"
        if not image.exists():
            self.skipTest("Ignored retained unpacked ModMode image unavailable")
        raw = image.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), ANALYSIS_PE_SHA)
        pe = struct.unpack_from("<I", raw, 0x3c)[0]
        count = struct.unpack_from("<H", raw, pe + 6)[0]
        optional_size = struct.unpack_from("<H", raw, pe + 20)[0]
        section_table = pe + 24 + optional_size
        for rva in FUNCTIONS.values():
            for ordinal in range(count):
                section = section_table + 40 * ordinal
                virtual_size, virtual_address, _, raw_pointer = struct.unpack_from("<IIII", raw, section + 8)
                if virtual_address <= rva < virtual_address + virtual_size:
                    offset = raw_pointer + rva - virtual_address
                    self.assertEqual(raw[offset:offset + len(PROLOGUE)//2].hex(), PROLOGUE)
                    break
            else:
                self.fail(f"Function RVA {rva:x} not found in retained PE")


if __name__ == "__main__":
    unittest.main()
