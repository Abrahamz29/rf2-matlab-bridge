import struct
import unittest

from tyres.tools.capture_rf2_qsa_matrix import digest
from tyres.tools.capture_rf2_sport_patch_raw import (
    AXES, EXPECTED_LABELS, EXPECTED_SIZES, decode_test,
)


def packet(test_id=5):
    rows = []
    raw = bytearray(sum(EXPECTED_SIZES))
    offset = 0
    for label, size in zip(EXPECTED_LABELS, EXPECTED_SIZES):
        rows.append({"label": label, "offset": offset, "size": size,
                     "address": hex(0x100000 + offset)})
        if label.endswith("qsa_controls"):
            struct.pack_into("<d", raw, offset + 0x18,
                             AXES["GaugePressure"] + 101325.0)
            struct.pack_into("<2d", raw, offset + 0x30,
                             AXES["CarcassTemperature"], 0.0)
            struct.pack_into("<3d", raw, offset + 0x40, 0.0, 0.0, 1.0)
            struct.pack_into("<d", raw, offset + 0x58, -0.03)
        elif label.endswith("qsa_contact_controls"):
            struct.pack_into("<d", raw, offset + 0x18, 0.003)
        elif label == "post_record_header":
            raw[offset + 0x80] = 1
        offset += size
    before = {"qsa": "0x123456", "controller": "0x654321"}
    meta = {"kind": "test", "test_id": test_id, "case_index": 0,
            "nodes": 49, "sections": 122, "qsa": before["qsa"],
            "controller": before["controller"], "total_bytes": len(raw),
            "ranges": rows, "sha256": digest(raw)}
    return meta, raw, before


class SportPatchRawTests(unittest.TestCase):
    def test_two_phase_layout_and_controls(self):
        meta, raw, before = packet()
        report = decode_test(meta, bytes(raw), before, 5)
        self.assertEqual(report["sample_count"], 49 * 13)
        self.assertEqual(report["outer_sections"], 13)
        self.assertEqual(report["controls"]["post"]["plane_height_m"], -0.03)

    def test_rejects_wrong_test_or_payload(self):
        meta, raw, before = packet()
        with self.assertRaisesRegex(ValueError, "identity"):
            decode_test(meta, bytes(raw), before, 6)
        raw[-1] = 1
        with self.assertRaisesRegex(ValueError, "digest"):
            decode_test(meta, bytes(raw), before, 5)

    def test_rejects_incomplete_and_changed_plane(self):
        meta, raw, before = packet()
        header = next(row for row in meta["ranges"]
                      if row["label"] == "post_record_header")
        raw[header["offset"] + 0x80] = 0
        meta["sha256"] = digest(raw)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            decode_test(meta, bytes(raw), before, 5)
        raw[header["offset"] + 0x80] = 1
        controls = next(row for row in meta["ranges"]
                        if row["label"] == "post_qsa_controls")
        struct.pack_into("<d", raw, controls["offset"] + 0x58, -0.04)
        meta["sha256"] = digest(raw)
        with self.assertRaisesRegex(ValueError, "plane changed"):
            decode_test(meta, bytes(raw), before, 5)


if __name__ == "__main__":
    unittest.main()
