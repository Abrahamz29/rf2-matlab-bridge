"""Synthetic narrow-rotation packet checks; no native process is used."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import struct

from tyres.tools.capture_rf2_sport_case5_narrow import (
    CELL_COUNT, CHUNK_CELLS, CHUNKS, COUNTERS, ROTATION_BYTES,
    CELL_PACKET_BYTES,
    _validate_rotation_packet, _validate_rotation_stability, digest,
)
from tyres.tools.capture_rf2_sport_case5_narrow_compare import (
    _first_field, _rotation_comparison,
)


class NarrowRotationPacketTest(unittest.TestCase):
    def packet(self, chunk=0):
        cells = min(CHUNK_CELLS, CELL_COUNT - chunk * CHUNK_CELLS)
        raw = bytes(cells * CELL_PACKET_BYTES)
        phase = "counter64_exit"
        meta = {"kind": "rotation_chunk", "phase": phase, "counter": 64,
                "chunk": chunk, "cells": cells, "test_id": 5,
                "thread": 17, "qsa": "0x100000", "controller": "0x200000",
                "state_begin": "0x300000", "cells_begin": "0x400000",
                "total_bytes": len(raw), "sha256": digest(raw)}
        return meta, raw

    def test_bounds_and_all_rotation_words(self):
        self.assertEqual(COUNTERS, (64, 65, 95, 96, 97, 128))
        self.assertEqual(CHUNKS, 12)
        self.assertEqual(CELL_COUNT * ROTATION_BYTES, 4_216_320)
        self.assertEqual(CELL_COUNT * CELL_PACKET_BYTES, 4_591_104)
        meta, raw = self.packet(CHUNKS - 1)
        row = _validate_rotation_packet(
            meta, raw, phase="counter64_exit", counter=64, chunk=CHUNKS - 1,
            stage={"thread": 17, "state_begin": "0x300000"},
            before={"qsa": "0x100000", "controller": "0x200000"})
        self.assertEqual(row["bytes"], len(raw))

    def test_rejects_changed_digest_and_allocation(self):
        meta, raw = self.packet()
        kwargs = dict(phase="counter64_exit", counter=64, chunk=0,
                      stage={"thread": 17, "state_begin": "0x300000"},
                      before={"qsa": "0x100000", "controller": "0x200000"})
        with self.assertRaisesRegex(ValueError, "identity/shape"):
            _validate_rotation_packet(meta, raw[:-8] + b"12345678", **kwargs)
        meta["state_begin"] = "0x300008"
        with self.assertRaisesRegex(ValueError, "identity/shape"):
            _validate_rotation_packet(meta, raw, **kwargs)

    def test_rejects_scheduler_rotation_mutation(self):
        chunks = [{"sha256": f"hash-{i}", "bytes": CELL_PACKET_BYTES}
                  for i in range(CHUNKS)]
        _validate_rotation_stability(chunks, [dict(row) for row in chunks])
        changed = [dict(row) for row in chunks]
        changed[5]["sha256"] = "mutated"
        with self.assertRaisesRegex(ValueError, "rotation or topology changed"):
            _validate_rotation_stability(chunks, changed)

    def test_rotation_comparator_detects_one_word(self):
        rotation = SimpleNamespace(rotation=(0.,) * 9)
        nodes = tuple((i,) * 8 for i in range(CELL_COUNT))
        cells = tuple(SimpleNamespace(nodes=row, tetra_records=(rotation,) * 10)
                      for row in nodes)
        state = SimpleNamespace(bulk_groups=(cells,))
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "counter64_exit-ranges.json").write_text(
                '{"state_begin":"0x300000"}', encoding="utf-8")
            for chunk in range(CHUNKS):
                count = min(CHUNK_CELLS, CELL_COUNT - chunk * CHUNK_CELLS)
                raw = bytearray(count * CELL_PACKET_BYTES)
                for i in range(count):
                    node = chunk * CHUNK_CELLS + i
                    struct.pack_into("<8Q", raw, i * CELL_PACKET_BYTES,
                                     *([0x300000 + node * 0xB0] * 8))
                (folder / f"counter64_exit_rot-{chunk:02d}.bin").write_bytes(
                    raw)
            exact = _rotation_comparison(folder, 64, "exit", state, nodes)
            self.assertEqual(exact["exact"], CELL_COUNT * 90)
            path = folder / "counter64_exit_rot-11.bin"
            raw = bytearray(path.read_bytes())
            struct.pack_into("<d", raw, len(raw)-8, 1.)
            path.write_bytes(raw)
            wrong = _rotation_comparison(folder, 64, "exit", state, nodes)
            self.assertEqual(wrong["exact"], CELL_COUNT * 90 - 1)
            self.assertEqual(wrong["first_mismatch"]["cell"], CELL_COUNT - 1)
            self.assertEqual(_first_field({"rotations": wrong,
                                           "vectors": {}, "scalars": {}}),
                             "rotations")


if __name__ == "__main__":
    unittest.main()
