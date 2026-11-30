"""Schema gates for the added Sport225 structural success packets."""
from __future__ import annotations

import json
from pathlib import Path
import struct
import unittest

from .capture_rf2_qsa_matrix import digest
from .capture_rf2_sport_patch_combined_early import (
    EARLY_BYTES, EARLY_LABELS, EARLY_SIZES, decode_early,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130"


def synthetic_case(test_id: int = 0):
    """Repack a hash-verified case-4 packet into a synthetic early schema."""
    before = json.loads((FIXTURE / "before.json").read_text(encoding="utf-8"))
    source_meta = json.loads((FIXTURE / "matrix-ranges.json").read_text(encoding="utf-8"))
    source_raw = (FIXTURE / "matrix.bin").read_bytes()
    assert digest(source_raw) == source_meta["sha256"]
    spans = {row["label"]: (row["address"],
                             source_raw[row["offset"]:row["offset"] + row["size"]])
             for row in source_meta["ranges"]}
    header = bytearray(spans["qsa_matrix_header"][1])
    header[0] = 1
    struct.pack_into("<I", header, 0x258, test_id)
    spans["qsa_matrix_header"] = (spans["qsa_matrix_header"][0], bytes(header))
    globals_ = b"".join(spans[k][1] for k in
                       ("previous_mean", "previous_previous_mean", "reference_mean",
                        "counter")) + b"\0" * 4 + spans["stagnant_samples"][1] + b"\0" * 4
    spans["scheduler_globals"] = (hex(int(before["loaded_image_base"], 16) + 0x4d1bfb0),
                                   globals_)
    raw = bytearray()
    ranges = []
    for label, size in zip(EARLY_LABELS, EARLY_SIZES):
        address, value = spans[label]
        assert len(value) == size
        ranges.append({"label": label, "address": address,
                       "offset": len(raw), "size": size})
        raw.extend(value)
    assert len(raw) == EARLY_BYTES
    meta = {"kind": "early", "test_id": test_id, "return_value": 1,
            "axisymmetric": True,
            "thread": source_meta["thread"], "qsa": before["qsa"],
            "controller": before["controller"],
            "state_begin": spans["states"][0], "profile_begin": spans["profile"][0],
            "lookup_base": source_meta["lookup_base"],
            "step": struct.unpack_from("<I", header, 4)[0],
            "total_bytes": len(raw), "ranges": ranges, "sha256": digest(raw)}
    return meta, bytes(raw), before


class StructuralPacketTests(unittest.TestCase):
    def test_decodes_all_three_case_ids(self):
        for test_id in (0, 1, 2):
            with self.subTest(test_id=test_id):
                meta, raw, before = synthetic_case(test_id)
                observed = decode_early(meta, raw, before, test_id)
                self.assertEqual(observed["test_id"], test_id)
                self.assertEqual(len(observed["matrix_row_major"]), 36)
                self.assertEqual(len(observed["baseline_header0_8"]), 9)

    def test_rejects_tampered_state_and_wrong_case(self):
        meta, raw, before = synthetic_case()
        modified = bytearray(raw)
        modified[EARLY_SIZES[0] + EARLY_SIZES[1] + 0x30] ^= 1
        with self.assertRaises(ValueError):
            decode_early(meta, bytes(modified), before, 0)
        with self.assertRaises(ValueError):
            decode_early(meta, raw, before, 1)

    def test_rejects_pointer_and_range_rebinding(self):
        meta, raw, before = synthetic_case()
        meta["ranges"][2]["address"] = "0x10000"
        with self.assertRaises(ValueError):
            decode_early(meta, raw, before, 0)
        meta, raw, before = synthetic_case()
        meta["ranges"][4]["offset"] += 8
        with self.assertRaises(ValueError):
            decode_early(meta, raw, before, 0)

    def test_rejects_unsuccessful_return(self):
        meta, raw, before = synthetic_case()
        meta["return_value"] = 0
        with self.assertRaises(ValueError):
            decode_early(meta, raw, before, 0)


if __name__ == "__main__":
    unittest.main()
