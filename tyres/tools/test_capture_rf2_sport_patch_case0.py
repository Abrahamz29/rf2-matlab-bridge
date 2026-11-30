import struct
import unittest

from tyres.tools.capture_rf2_sport_patch_case0 import (
    AXES, EXPECTED_LABELS, EXPECTED_SIZES, decode_packet,
)
from tyres.tools.capture_rf2_qsa_matrix import digest
from tyres.tools.compare_sport_patch_case0 import compare


def packet():
    offset = 0
    rows = []
    raw = bytearray(sum(EXPECTED_SIZES))
    for label, size in zip(EXPECTED_LABELS, EXPECTED_SIZES):
        rows.append({"label": label, "offset": offset, "size": size,
                     "address": hex(0x100000 + offset)})
        if label == "qsa_test_controls":
            struct.pack_into("<d", raw, offset + 0x18, AXES["GaugePressure"] + 101325.0)
            struct.pack_into("<2d", raw, offset + 0x30,
                             AXES["CarcassTemperature"], 0.0)
        elif label == "qsa_contact_controls":
            struct.pack_into("<d", raw, offset + 0x18, 0.001)
        elif label.startswith("record_header_"):
            raw[offset + 0x80] = 1
        offset += size
    before = {"qsa": "0x123456", "controller": "0x654321"}
    meta = {"kind": "patch", "test_id": 14, "case_index": 0,
            "nodes": 49, "sections": 122, "qsa": before["qsa"],
            "controller": before["controller"], "total_bytes": len(raw),
            "ranges": rows, "sha256": digest(raw)}
    return meta, raw, before


class SportPatchRecorderTests(unittest.TestCase):
    def test_packet_layout_and_operating_point(self):
        meta, raw, before = packet()
        report = decode_packet(meta, bytes(raw), before)
        self.assertEqual(report["test_id"], 14)
        self.assertEqual(report["sample_records"], 10)
        self.assertEqual(report["d_float32_count"], 49 * 12 * 13)
        self.assertEqual(report["operating_point"]["pressure_pa"], 335425.0)

    def test_rejects_wrong_case_and_modified_payload(self):
        meta, raw, before = packet()
        meta["test_id"] = 13
        with self.assertRaisesRegex(ValueError, "identity"):
            decode_packet(meta, bytes(raw), before)
        meta["test_id"] = 14
        raw[-1] = 1
        with self.assertRaisesRegex(ValueError, "digest"):
            decode_packet(meta, bytes(raw), before)

    def test_rejects_incomplete_record(self):
        meta, raw, before = packet()
        row = next(row for row in meta["ranges"] if row["label"] == "record_header_5")
        raw[row["offset"] + 0x80] = 0
        meta["sha256"] = digest(raw)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            decode_packet(meta, bytes(raw), before)

    def test_zero_d_replay_from_monotone_observed_records(self):
        meta, raw, before = packet()
        for test in range(10):
            row = next(row for row in meta["ranges"]
                       if row["label"] == f"record_samples_{test}")
            for sample in range(49 * 13):
                struct.pack_into("<d", raw, row["offset"] + sample * 0x20,
                                 float(test) * 0.001)
        meta["sha256"] = digest(raw)
        report = compare(meta, bytes(raw), before)
        self.assertEqual(report["compared_float32"], 49 * 12 * 13)
        self.assertEqual(report["exact_float32"], 49 * 12 * 13)


if __name__ == "__main__":
    unittest.main()
