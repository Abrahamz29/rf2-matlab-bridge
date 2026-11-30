import struct
import unittest

from tyres.tools.capture_rf2_qsa_matrix import digest
from tyres.tools.capture_rf2_sport_patch_first_contact import decode_stage
from tyres.tools.capture_rf2_sport_patch_step import (
    AXES, COMMON_LABELS, COMMON_SIZES, NODES,
)


def packet(phase="force_exit", step=37):
    labels = COMMON_LABELS + (("profile",) if phase == "force_entry" else ())
    sizes = COMMON_SIZES + ((NODES * 0x2d0,) if phase == "force_entry" else ())
    raw = bytearray(sum(sizes))
    rows = []
    offset = 0
    for label, size in zip(labels, sizes):
        rows.append({"label": label, "offset": offset, "size": size,
                     "address": hex(0x100000 + offset)})
        if label == "qsa_header":
            raw[offset + 0x40] = 1
            struct.pack_into("<I", raw, offset + 4, step)
            struct.pack_into("<II", raw, offset + 0x118, 2, 122)
            struct.pack_into("<I", raw, offset + 0x258, 5)
            struct.pack_into("<d", raw, offset + 0x48,
                             AXES["GaugePressure"] + 101325.0)
            struct.pack_into("<2d", raw, offset + 0x60,
                             AXES["CarcassTemperature"], 0.0)
            struct.pack_into("<3d", raw, offset + 0x70, 0.0, 1.0, 0.0)
            struct.pack_into("<d", raw, offset + 0x88, -0.28)
        offset += size
    before = {"qsa": "0x123456", "controller": "0x654321"}
    meta = {"kind": "stage", "phase": phase, "test_id": 5, "step": step,
            "qsa": before["qsa"], "controller": before["controller"],
            "contact": {"positive": 12, "maximum": 7.0},
            "total_bytes": len(raw), "ranges": rows, "sha256": digest(raw)}
    return meta, raw, before


class FirstPositiveContactDecoderTests(unittest.TestCase):
    def test_variable_step_and_entry_profile(self):
        meta, raw, before = packet("force_entry")
        report = decode_stage(meta, raw, before, "force_entry", 37)
        self.assertEqual(report["step"], 37)
        self.assertEqual(report["contact"]["positive"], 12)
        self.assertIsNotNone(report["profile_sha256"])

    def test_rejects_changed_step_or_missing_trigger(self):
        meta, raw, before = packet()
        with self.assertRaisesRegex(ValueError, "identity"):
            decode_stage(meta, raw, before, "force_exit", 36)
        meta["contact"]["positive"] = 0
        with self.assertRaisesRegex(ValueError, "trigger"):
            decode_stage(meta, raw, before, "force_exit", 37)


if __name__ == "__main__":
    unittest.main()
