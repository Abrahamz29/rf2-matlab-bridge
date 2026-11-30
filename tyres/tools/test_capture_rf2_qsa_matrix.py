"""Synthetic packet tests for the completed-case capture boundary."""
import struct
import unittest
from pathlib import Path

from tyres.tools.capture_rf2_qsa_matrix import R1_STRUCTURAL_TEST_LIMIT, decode_packet, digest
from tyres.tools.tgm_lookup_extract import parse_qsa_axes, parse_sections


def fixture():
    qsa, controller = 0x100000, 0x200000
    header = bytearray(0x3d8)
    header[0x40] = 1
    struct.pack_into("<II", header, 0x118, 1, 1)
    struct.pack_into("<QQ", header, 0x100, 0x300000, 0x300000 + 0x2d0)
    struct.pack_into("<QQ", header, 0x150, 0x400000, 0x400000 + 0xb0)
    struct.pack_into("<I", header, 0x258, 4)
    for i in range(6):
        struct.pack_into("<d", header, 0x2b8 + 8 * (6 * i + i), 1.0)
    profile = bytearray(0x2d0)
    struct.pack_into("<3d", profile, 0, 0.1, 0.2, 0.3)
    record = bytearray((24 + 4) * 8)
    struct.pack_into("<2d", record, 24, 0.01, 0.02)
    for i in range(12):
        struct.pack_into("<d", record, (12 + i) * 8, float(i + 1))
    values = [
        ("qsa_matrix_header", qsa, bytes(header)),
        ("total_mass", qsa + 0xa88, struct.pack("<d", 8.4)),
        ("states", 0x400000, bytes(0xb0)),
        ("profile", 0x300000, bytes(profile)),
        ("lookup_record", 0x500000, bytes(record)),
        ("previous_mean", 0x600000, bytes(8)),
        ("previous_previous_mean", 0x600008, bytes(8)),
        ("reference_mean", 0x600010, bytes(8)),
        ("counter", 0x600018, bytes(4)),
        ("stagnant_samples", 0x60001c, bytes(4)),
    ]
    raw = bytearray()
    ranges = []
    for name, address, chunk in values:
        ranges.append(dict(label=name, address=hex(address), size=len(chunk), offset=len(raw)))
        raw.extend(chunk)
    meta = dict(kind="matrix", test_id=4, grid_index=0, axis_counts=[1, 1, 1], thread=7, qsa=hex(qsa), controller=hex(controller),
                lookup_base=hex(0x500000), record=hex(0x500000), total_bytes=len(raw), ranges=ranges,
                sha256=digest(raw))
    identity = dict(qsa=hex(qsa), controller=hex(controller), nodes=1, layers=1, sections=1,
                    profile=[dict(outer=(0.1, 0.2, 0.3))])
    return meta, bytes(raw), identity


class MatrixPacketTests(unittest.TestCase):
    def test_r1_structural_limit_excludes_patch_cases(self):
        tgm = (Path(__file__).resolve().parents[1] / "cache" / "tgm" /
               "BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm")
        axes = parse_qsa_axes(parse_sections(tgm.read_text(encoding="utf-8"))["QuasiStaticAnalysis"])
        counts = [len(axes[key]) for key in ("GaugePressure", "CarcassTemperature", "RotationSquared")]
        self.assertEqual(counts, [5, 3, 4])
        self.assertEqual(R1_STRUCTURAL_TEST_LIMIT, 5 * counts[0] * counts[1] * counts[2])

    def test_completed_same_epoch_record(self):
        meta, raw, identity = fixture()
        result = decode_packet(meta, raw, identity)
        self.assertEqual(result["test_id"], 4)
        self.assertEqual(result["baseline_x_rx"], (0.01, 0.02))
        self.assertEqual(len(result["matrix_row_major"]), 36)
        self.assertEqual(result["stored_inverse12"], tuple(float(i) for i in range(1, 13)))

    def test_rejects_wrong_test_or_record_index(self):
        meta, raw, identity = fixture()
        meta["test_id"] = 3
        with self.assertRaisesRegex(ValueError, "case-4"):
            decode_packet(meta, raw, identity)
        meta["test_id"] = 4
        meta["record"] = hex(0x500008)
        with self.assertRaisesRegex(ValueError, "record"):
            decode_packet(meta, raw, identity)

    def test_rejects_wrong_raw_hash(self):
        meta, raw, identity = fixture()
        with self.assertRaisesRegex(ValueError, "hash"):
            decode_packet(meta, raw[:-1] + b"x", identity)


if __name__ == "__main__":
    unittest.main()
