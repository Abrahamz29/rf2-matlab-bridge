import struct
import unittest

from tyres.tools.capture_rf2_qsa_matrix import digest
from tyres.tools.capture_rf2_sport_patch_step import (
    AXES, COMMON_LABELS, COMMON_SIZES, NODES, decode_stage,
)


def packet(phase="force_entry"):
    labels = COMMON_LABELS + (("profile",) if phase == "step_entry" else ())
    sizes = COMMON_SIZES + ((NODES * 0x2d0,) if phase == "step_entry" else ())
    raw = bytearray(sum(sizes))
    rows = []
    offset = 0
    for label, size in zip(labels, sizes):
        rows.append({"label": label, "offset": offset, "size": size,
                     "address": hex(0x100000 + offset)})
        if label == "qsa_header":
            raw[offset + 0x40] = 1
            struct.pack_into("<I", raw, offset + 4,
                             0xffffffff if phase == "step_entry" else 0)
            struct.pack_into("<II", raw, offset + 0x118, 2, 122)
            struct.pack_into("<I", raw, offset + 0x258, 5)
            struct.pack_into("<d", raw, offset + 0x48,
                             AXES["GaugePressure"] + 101325.0)
            struct.pack_into("<2d", raw, offset + 0x60,
                             AXES["CarcassTemperature"], 0.0)
            struct.pack_into("<3d", raw, offset + 0x70, 0.0, 1.0, 0.0)
            struct.pack_into("<d", raw, offset + 0x88, -0.316)
        elif label == "scheduler_globals":
            struct.pack_into("<II", raw, offset + 0x18, 122800, 10)
        offset += size
    before = {"qsa": "0x123456", "controller": "0x654321"}
    meta = {"kind": "stage", "phase": phase, "test_id": 5, "step": 0,
            "qsa": before["qsa"], "controller": before["controller"],
            "total_bytes": len(raw), "ranges": rows, "sha256": digest(raw)}
    return meta, raw, before


class SportPatchStepDecoderTests(unittest.TestCase):
    def test_force_entry_packet(self):
        meta, raw, before = packet()
        report = decode_stage(meta, raw, before, "force_entry")
        self.assertEqual(report["state_nodes"], 49 * 2 * 122)
        self.assertEqual(report["step_counter"], 0)
        self.assertEqual(report["pressure_pa"], 335425.0)
        self.assertEqual(report["scheduler"]["step_counter"], 122800)

    def test_step_entry_counter_and_profile(self):
        meta, raw, before = packet("step_entry")
        report = decode_stage(meta, raw, before, "step_entry")
        self.assertEqual(report["step_counter"], 0xffffffff)
        self.assertIsNotNone(report["profile_sha256"])

    def test_rejects_wrong_phase_or_changed_counter(self):
        meta, raw, before = packet()
        with self.assertRaisesRegex(ValueError, "identity"):
            decode_stage(meta, raw, before, "post_bulk")
        struct.pack_into("<I", raw, 4, 1)
        meta["sha256"] = digest(raw)
        with self.assertRaisesRegex(ValueError, "counter"):
            decode_stage(meta, raw, before, "force_entry")


if __name__ == "__main__":
    unittest.main()
