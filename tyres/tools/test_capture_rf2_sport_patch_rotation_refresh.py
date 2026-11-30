"""Synthetic packet-contract checks; no native process is attached."""
from __future__ import annotations

import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import tyres.tools.capture_rf2_sport_patch_rotation_refresh as history
from tyres.tools.capture_rf2_sport_patch_rotation_refresh import (
    CELL_COUNT, CELL_SIZE, CHUNK_CELLS, COLOR_COUNTS, EXPECTED, STATE_BYTES,
    _decode_packet, validate_bulk_idle, validate_packets,
)
from tyres.tools.capture_rf2_sport_patch_step import LAYERS, SECTIONS
from tyres.tools.capture_rf2_sport_qsa_matrix_probe import AXES
from tyres.tools.capture_rf2_qsa_matrix import digest
from tyres.tools.compare_sport_step538_bulk_history import _cell


BEFORE = {"qsa": "0x100000", "controller": "0x200000"}
CELLS = 0x300000
STATE = 0x2000000


def _packet(out: Path, name: str, raw: bytes, address: int,
            *, group_counts=None) -> None:
    (out / f"{name}.bin").write_bytes(raw)
    meta = {"kind": "bulk_history_packet", "name": name, "test_id": 5,
            "step": 512, "qsa": BEFORE["qsa"], "controller": BEFORE["controller"],
            "thread": 121, "state_begin": hex(STATE), "cells_begin": hex(CELLS),
            "address": hex(address), "total_bytes": len(raw), "sha256": digest(raw)}
    if group_counts is not None:
        meta["group_counts"] = group_counts
    (out / f"{name}-ranges.json").write_text(json.dumps(meta), encoding="utf-8")


def _state() -> bytes:
    header = bytearray(0x2a0)
    header[0x40] = 1
    struct.pack_into("<d", header, 0x48, AXES["GaugePressure"] + 101325.)
    struct.pack_into("<2d", header, 0x60, AXES["CarcassTemperature"], 0.)
    struct.pack_into("<II", header, 0x118, LAYERS, SECTIONS)
    struct.pack_into("<I", header, 0x258, 5)
    struct.pack_into("<I", header, 4, 512)
    return bytes(header) + bytes(STATE_BYTES)


class BulkHistoryPacketTest(unittest.TestCase):
    def test_cell_record_offsets_and_node_pointers(self):
        raw = bytearray(CELL_SIZE)
        nodes = tuple(range(8))
        struct.pack_into("<8Q", raw, 0, *(STATE+i*0xb0 for i in nodes))
        struct.pack_into("<24d", raw, 0x40, *(float(i) for i in range(24)))
        struct.pack_into("<d", raw, 0x100, 1.25)
        struct.pack_into("<9d", raw, 0x108, *(float(i+1) for i in range(9)))
        struct.pack_into("<12d", raw, 0x108+0x48, *(float(i+10) for i in range(12)))
        struct.pack_into("<2d", raw, 0x108+0xa8, 2.0, 3.0)
        struct.pack_into("<12d", raw, 0x108+0xb8, *(float(i+30) for i in range(12)))
        actual, reference, thermal, records = _cell(bytes(raw), STATE, nodes)
        self.assertEqual(actual, nodes)
        self.assertEqual(reference[0], (0.0, 1.0, 2.0))
        self.assertEqual(thermal, 1.25)
        self.assertEqual(records[0].rotation, tuple(float(i+1) for i in range(9)))
        self.assertEqual(records[0].gradients[0], (10.0, 11.0, 12.0))
        self.assertEqual((records[0].lambda_scaled, records[0].mu_scaled), (2.0, 3.0))
        self.assertEqual(records[0].geometry_map[0], (30.0, 31.0, 32.0))
        with self.assertRaisesRegex(ValueError, "topology"):
            _cell(bytes(raw), STATE, tuple(reversed(nodes)))

    def test_idle_force_scratch_is_allowed_but_prior_force_is_not(self):
        zero_history = {"previous_mean": 0.0, "previous_previous_mean": 0.0,
                        "reference_mean": 0.0, "counter": 0, "stagnant_samples": 0}
        before = {"pid": 81, "source_sha256": history.EXE_SHA,
                  "tgm_sha256": history.PROBE_SHA, "nodes": 1,
                  "layers": 2, "sections": 1, "profile": [{}],
                  "step_counter": 0xffffffff, "ui_flags": {"physics": 0},
                  "automatic_scheduler": {"adaptive_history_stable": True,
                      "before": {"adaptive_history": zero_history},
                      "after": {"adaptive_history": zero_history.copy()}},
                  "states": [{"force": (10.0, -2.0, 1.0),
                              "velocity": (0.0, 0.0, 0.0),
                              "previous_force": (0.0, 0.0, 0.0)}]}
        with (patch.object(history, "NODES", 1), patch.object(history, "SECTIONS", 1),
              patch.object(history, "STATE_COUNT", 1)):
            validate_bulk_idle(before, 81)
            before["states"][0]["previous_force"] = (0.0, 0.1, 0.0)
            with self.assertRaisesRegex(ValueError, "prior force"):
                validate_bulk_idle(before, 81)

    def test_complete_contract_and_color_coverage(self):
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary)
            state = _state()
            _packet(out, "pre", state, int(BEFORE["qsa"], 16))
            pointers = struct.pack(f"<{CELL_COUNT}Q", *(
                CELLS + i*CELL_SIZE for i in range(CELL_COUNT)))
            _packet(out, "groups", pointers, int(BEFORE["qsa"], 16)+0x180,
                    group_counts=list(COLOR_COUNTS))
            for name in EXPECTED:
                if not name.startswith("cells-"):
                    continue
                i = int(name.split("-")[1])
                count = min(CHUNK_CELLS, CELL_COUNT-i*CHUNK_CELLS)
                _packet(out, name, bytes(count*CELL_SIZE),
                        CELLS+i*CHUNK_CELLS*CELL_SIZE)
            _packet(out, "post", state, int(BEFORE["qsa"], 16))
            observation = validate_packets(out, BEFORE)
            self.assertEqual(observation["cell_count"], CELL_COUNT)
            self.assertEqual(observation["force_changed_nodes"], 0)
            self.assertEqual(len(observation["packets"]), len(EXPECTED))
            bad = bytearray(pointers)
            struct.pack_into("<Q", bad, 8, CELLS)
            _packet(out, "groups", bytes(bad), int(BEFORE["qsa"], 16)+0x180,
                    group_counts=list(COLOR_COUNTS))
            with self.assertRaisesRegex(ValueError, "cover each cell"):
                validate_packets(out, BEFORE)

    def test_rejects_wrong_step(self):
        raw = _state()
        meta = {"kind": "bulk_history_packet", "name": "pre", "test_id": 5,
                "step": 511, "qsa": BEFORE["qsa"],
                "controller": BEFORE["controller"], "thread": 121,
                "address": BEFORE["qsa"], "total_bytes": len(raw),
                "sha256": digest(raw)}
        with self.assertRaisesRegex(ValueError, "identity"):
            _decode_packet(meta, raw, BEFORE, "pre")


if __name__ == "__main__":
    unittest.main()
