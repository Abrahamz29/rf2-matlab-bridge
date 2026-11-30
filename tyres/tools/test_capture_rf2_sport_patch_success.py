"""Synthetic packet gates for the bounded ID5 success recorder."""
import copy
import hashlib
import struct
import unittest

from tyres.tools.capture_rf2_sport_patch_success import (
    AXES, COUNT, LABELS, SIZES, decode_success,
)


def fixture():
    before = {"qsa": "0x10000000", "controller": "0x10001000",
              "loaded_image_base": "0x140000000"}
    qsa = bytearray(SIZES[0])
    qsa[0x40] = 1
    struct.pack_into("<I", qsa, 4, 600)
    struct.pack_into("<II", qsa, 0x118, 2, 122)
    struct.pack_into("<I", qsa, 0x258, 5)
    struct.pack_into("<d", qsa, 0x48, AXES["GaugePressure"] + 101325.)
    struct.pack_into("<d", qsa, 0x60, AXES["CarcassTemperature"])
    struct.pack_into("<d", qsa, 0x68, 0.)
    struct.pack_into("<4d", qsa, 0x18, .9, 0., .995, 0.)
    state_addr, record_addr, samples_addr = 0x20000000, 0x30000000, 0x40000000
    struct.pack_into("<Q", qsa, 0x150, state_addr)
    struct.pack_into("<Q", qsa, 0x158, state_addr + SIZES[1])
    struct.pack_into("<Q", qsa, 0x3d8, record_addr)
    struct.pack_into("<Q", qsa, 0x3e0, record_addr + 10*0xb8)
    state = bytearray(SIZES[1])
    for i in range(COUNT):
        struct.pack_into("<d", state, i*0xb0+0x48, 1.)
    history = bytearray(SIZES[2])
    struct.pack_into("<3dI4xI", history, 0, .1, .2, .3, 100, 2)
    record = bytearray(SIZES[3])
    record[0x80] = 1
    struct.pack_into("<Q", record, 0xa0, samples_addr)
    struct.pack_into("<Q", record, 0xa8, samples_addr + SIZES[4])
    samples = bytes(SIZES[4])
    raw = bytes(qsa) + bytes(state) + bytes(history) + bytes(record) + samples
    addresses = [int(before["qsa"], 16), state_addr,
                 int(before["loaded_image_base"], 16) + 0x4d1bfb0,
                 record_addr, samples_addr]
    rows = []
    offset = 0
    for label, size, address in zip(LABELS, SIZES, addresses):
        rows.append({"label": label, "size": size, "offset": offset,
                     "address": hex(address)})
        offset += size
    meta = {"kind": "success", "test_id": 5, "qsa": before["qsa"],
            "controller": before["controller"], "nodes": 49, "sections": 122,
            "total_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "thread": 3, "step": 600, "ranges": rows}
    return before, meta, raw


class SuccessPacketTests(unittest.TestCase):
    def test_valid_full_state(self):
        before, meta, raw = fixture()
        out = decode_success(meta, raw, before)
        self.assertEqual(out["step"], 600)
        self.assertEqual(out["scheduler"]["counter"], 100)
        self.assertEqual(out["scheduler"]["stagnant_samples"], 2)

    def test_reject_wrong_allocation(self):
        before, meta, raw = fixture()
        meta = copy.deepcopy(meta)
        meta["ranges"][1]["address"] = "0x20000008"
        with self.assertRaisesRegex(ValueError, "allocation"):
            decode_success(meta, raw, before)

    def test_reject_wrong_digest(self):
        before, meta, raw = fixture()
        with self.assertRaisesRegex(ValueError, "digest"):
            decode_success(meta, raw[:-1] + b"x", before)


if __name__ == "__main__":
    unittest.main()
