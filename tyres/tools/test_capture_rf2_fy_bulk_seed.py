"""Focused bulk-seed packet gates; no process or Frida is started."""
from __future__ import annotations

from pathlib import Path
import struct
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_rf2_fy_bulk_seed import (
    CELL_COUNT, CELL_INDICES, CELL_STRIDE, STATE_BYTES, digest, split_packet,
)


def synthetic_packet():
    qsa = 0x10000000
    state = 0x20000000
    bulk = 0x30000000
    header = bytearray(0x2A0)
    struct.pack_into("<QQ", header, 0x150, state, state + STATE_BYTES)
    struct.pack_into("<QQ", header, 0x168, bulk, bulk + CELL_COUNT * CELL_STRIDE)
    parts = [("qsa_header", qsa, header), ("states", state, b"s"),
             ("total_mass", qsa + 0xA88, b"m"), ("profile", 0x40000000, b"p")]
    for index in CELL_INDICES:
        cell = bytearray(CELL_STRIDE)
        struct.pack_into("<8Q", cell, 0, *(state + i * 0xB0 for i in range(8)))
        parts.append((f"bulk_{index}", bulk + index * CELL_STRIDE, cell))
    raw = bytearray()
    ranges = []
    for label, address, data in parts:
        ranges.append({"label": label, "address": hex(address),
                       "offset": len(raw), "size": len(data)})
        raw.extend(data)
    meta = {"kind": "stage", "phase": "entry", "target_step": 1,
            "ranges": ranges, "total_bytes": len(raw), "sha256": digest(raw)}
    return meta, bytes(raw), {"qsa": hex(qsa)}


def test_bulk_seed_packet_accepts_bounded_cells():
    assert len(CELL_INDICES) == 15
    meta, raw, before = synthetic_packet()
    with patch("capture_rf2_fy_bulk_seed.decode_force_packet", return_value={"phase": "entry"}):
        force, result = split_packet(meta, raw, before, "entry")
    assert force == {"phase": "entry"}
    assert len(result["cells"]) == 15
    assert result["cells"][0]["state_indices"] == list(range(8))


def test_bulk_seed_packet_rejects_wrong_pointer():
    meta, raw, before = synthetic_packet()
    raw = bytearray(raw)
    cell_offset = meta["ranges"][4]["offset"]
    struct.pack_into("<Q", raw, cell_offset, 0xDEADBEEF)
    meta["sha256"] = digest(raw)
    with patch("capture_rf2_fy_bulk_seed.decode_force_packet", return_value={}):
        try:
            split_packet(meta, bytes(raw), before, "entry")
        except ValueError as exc:
            assert "pointer" in str(exc)
        else:
            raise AssertionError("Out-of-vector node pointer was accepted")


def test_bulk_seed_packet_rejects_wrong_digest():
    meta, raw, before = synthetic_packet()
    meta["sha256"] = "0" * 64
    with patch("capture_rf2_fy_bulk_seed.decode_force_packet", return_value={}):
        try:
            split_packet(meta, raw, before, "entry")
        except ValueError as exc:
            assert "hash" in str(exc)
        else:
            raise AssertionError("Mismatched raw digest was accepted")
