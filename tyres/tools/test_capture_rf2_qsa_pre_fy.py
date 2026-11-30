"""Offline gates for the successful-Mx native packet route."""
import struct
import unittest

from tyres.tools.capture_rf2_qsa_pre_fy import decode_pre_fy, pre_fy_script
from tyres.tools.capture_rf2_qsa_matrix import LABELS, digest
from tyres.reconstruction.qsa_compliance import invert_compliance


def packet():
    qsa, state_addr, profile_addr, record_addr = 0x200000000, 0x300000000, 0x400000000, 0x500000000
    before = {"qsa": hex(qsa), "controller": hex(0x600000000), "nodes": 1,
              "layers": 2, "sections": 1, "profile": [{"outer": [0.3, 0.1, 0.01]}]}
    header = bytearray(0x3d8)
    header[0] = 1  # Test 2 is still axisymmetric at its successful return.
    header[0x40] = 1
    struct.pack_into("<II", header, 0x118, 2, 1)
    struct.pack_into("<QQ", header, 0x150, state_addr, state_addr + 2 * 0xb0)
    struct.pack_into("<QQ", header, 0x100, profile_addr, profile_addr + 0x2d0)
    struct.pack_into("<I", header, 0x258, 2)
    struct.pack_into("<ddd", header, 0x48, 311325.0, 0.0, 0.0)
    struct.pack_into("<d", header, 0x60, 348.15)
    matrix = [[float(i == j) for j in range(6)] for i in range(6)]
    matrix[0][0], matrix[0][3] = 2.0, 0.25
    matrix[3][0], matrix[3][3] = -0.5, 3.0
    struct.pack_into("<36d", header, 0x2b8, *(v for row in matrix for v in row))
    record = bytearray((24 + 4) * 8)
    struct.pack_into("<2d", record, 3 * 8, 0.2, 0.01)
    struct.pack_into("<12d", record, 12 * 8, *invert_compliance(matrix)["header12_23"])
    profile = bytearray(0x2d0)
    struct.pack_into("<3d", profile, 0, 0.3, 0.1, 0.01)
    entries = [(qsa, bytes(header)), (qsa + 0xa88, struct.pack("<d", 8.0)),
               (state_addr, bytes(2 * 0xb0)), (profile_addr, bytes(profile)),
               (record_addr, bytes(record))]
    entries.extend((0x700000000 + i * 32, bytes(8 if i < 3 else 4)) for i in range(5))
    raw = b"".join(blob for _, blob in entries)
    offset = 0
    ranges = []
    for label, (address, blob) in zip(LABELS, entries):
        ranges.append({"label": label, "address": hex(address), "offset": offset, "size": len(blob)})
        offset += len(blob)
    meta = {"kind": "matrix", "test_id": 2, "grid_index": 0,
            "axis_counts": [1, 1, 1], "qsa": before["qsa"],
            "controller": before["controller"], "thread": 7,
            "lookup_base": hex(record_addr), "record": hex(record_addr),
            "total_bytes": len(raw), "sha256": digest(raw), "ranges": ranges}
    return meta, raw, before


class PreFyTests(unittest.TestCase):
    def test_selector_targets_only_successful_mx_return(self):
        before = {"loaded_image_base": "0x100000000", "qsa": "0x200000000",
                  "controller": "0x300000000",
                  "profile": [{"outer": [1.0, 2.0, 3.0]}] * 69}
        script = pre_fy_script(before)
        self.assertIn("if(id!==2||id>=cfg.structural_test_limit)return;", script)
        self.assertIn("ret.toUInt32()!==1", script)
        self.assertIn("qsa.readU8()!==1", script)
        self.assertNotIn("qsa.readU8()!==0", script)
        self.assertNotIn("const cfg=CONFIG", script)

    def test_accepts_intermediate_mx_matrix(self):
        meta, raw, before = packet()
        result = decode_pre_fy(meta, raw, before)
        self.assertEqual(result["test_id"], 2)
        self.assertEqual(result["absolute_pressure_pa"], 311325.0)
        self.assertEqual(result["gauge_pressure_pa"], 210000.0)
        self.assertEqual(result["max_inverse12_abs_difference"], 0.0)

    def test_rejects_unexpected_fy_value(self):
        meta, raw, before = packet()
        data = bytearray(raw)
        struct.pack_into("<d", data, 0x2b8 + (1 * 6 + 1) * 8, 1.1)
        meta["sha256"] = digest(data)
        with self.assertRaisesRegex(ValueError, "Pre-Fy matrix"):
            decode_pre_fy(meta, bytes(data), before)

    def test_rejects_wrong_case_even_with_valid_hash(self):
        meta, raw, before = packet()
        meta["test_id"] = 4
        with self.assertRaisesRegex(ValueError, "case-2"):
            decode_pre_fy(meta, raw, before)


if __name__ == "__main__":
    unittest.main()
