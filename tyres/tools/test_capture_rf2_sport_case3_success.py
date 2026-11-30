"""Packet integrity checks for the prepared Sport225 Fy-return recorder."""
from __future__ import annotations

import copy
import json
import struct
import unittest

from tyres.tools.capture_rf2_qsa_matrix import LABELS, digest
from tyres.tools.capture_rf2_sport_case3_success import (
    NODES, PACKET_BYTES, PROFILE_BYTES, RECORD_BYTES, STATE_BYTES,
    case3_script, decode_case3,
)
from tyres.tools.capture_rf2_sport_qsa_matrix_probe import AXES


def fixture():
    base, qsa, controller, state, profile, lookup = (
        0x140000000, 0x200000000, 0x200100000, 0x210000000,
        0x220000000, 0x230000000)
    mass = 11.311250722447982
    before = {"loaded_image_base": hex(base), "qsa": hex(qsa),
              "controller": hex(controller), "total_mass": mass,
              "profile": [{"outer": [0., 0., 0.]} for _ in range(NODES)]}
    header = bytearray(0x3D8)
    header[0x40] = 1
    struct.pack_into("<I", header, 4, 12399)
    struct.pack_into("<QQ", header, 0x100, profile, profile + PROFILE_BYTES)
    struct.pack_into("<II", header, 0x118, 2, 122)
    struct.pack_into("<QQ", header, 0x150, state, state + STATE_BYTES)
    struct.pack_into("<I", header, 0x258, 3)
    struct.pack_into("<d", header, 0x48, AXES["GaugePressure"] + 101325.)
    struct.pack_into("<d", header, 0x60, AXES["CarcassTemperature"])
    struct.pack_into("<3d", header, 0xc8, 0., mass * 40., 0.)
    profile_raw = bytes(PROFILE_BYTES)
    data = [bytes(header), struct.pack("<d", mass), bytes(STATE_BYTES),
            profile_raw, bytes(RECORD_BYTES),
            struct.pack("<d", .001), struct.pack("<d", .002),
            struct.pack("<d", .003), struct.pack("<I", 12400),
            struct.pack("<I", 0)]
    addresses = [qsa, qsa + 0xA88, state, profile, lookup,
                 base + 0x4D1BFB0, base + 0x4D1BFB8,
                 base + 0x4D1BFC0, base + 0x4D1BFC8,
                 base + 0x4D1BFD0]
    rows = []
    offset = 0
    for label, address, part in zip(LABELS, addresses, data):
        rows.append({"label": label, "address": hex(address),
                     "offset": offset, "size": len(part)})
        offset += len(part)
    raw = b"".join(data)
    assert len(raw) == PACKET_BYTES
    meta = {"kind": "matrix", "test_id": 3, "grid_index": 0,
            "axis_counts": [1, 1, 1], "qsa": before["qsa"],
            "controller": before["controller"], "thread": 123,
            "lookup_base": hex(lookup), "record": hex(lookup),
            "total_bytes": len(raw), "ranges": rows, "sha256": digest(raw)}
    return meta, raw, before


class Case3RecorderTest(unittest.TestCase):
    def test_exact_bounded_synthetic_packet(self):
        meta, raw, before = fixture()
        result = decode_case3(meta, raw, before)
        self.assertEqual((result["status"], result["test_id"],
                          result["completed_steps"]), ("captured", 3, 12400))

    def test_rejects_nonconverged_force_even_with_valid_hash(self):
        meta, raw, before = fixture()
        mutated = bytearray(raw)
        struct.pack_into("<3d", mutated, 0x3D8 + 8, 100., 0., 0.)
        meta["sha256"] = digest(mutated)
        with self.assertRaisesRegex(ValueError, "convergence"):
            decode_case3(meta, bytes(mutated), before)

    def test_rejects_case_or_source_tamper(self):
        meta, raw, before = fixture()
        altered = copy.deepcopy(meta)
        altered["test_id"] = 4
        with self.assertRaisesRegex(ValueError, "identity"):
            decode_case3(altered, raw, before)
        altered = copy.deepcopy(meta)
        altered["ranges"][2]["size"] -= 1
        with self.assertRaises(ValueError):
            decode_case3(altered, raw, before)

    def test_hook_selects_only_case3(self):
        _, _, before = fixture()
        script = case3_script(before, bytes(RECORD_BYTES))
        self.assertIn("if(id!==3||id>=cfg.structural_test_limit)return;", script)
        self.assertNotIn("if(id%5!==4||id>=cfg.structural_test_limit)return;", script)


if __name__ == "__main__":
    unittest.main()
