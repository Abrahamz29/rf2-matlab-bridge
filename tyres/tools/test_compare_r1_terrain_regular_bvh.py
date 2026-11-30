"""Synthetic same-call terrain packets for regular aac590 source comparison."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tyres.tools.capture_r1_precontact_frame import R1_SHA
from tyres.tools.capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from tyres.tools.capture_r1_precontact_terrain import validate_combined_directory
from tyres.tools.compare_r1_terrain_regular_bvh import compare
from tyres.tools.test_r1_precontact_terrain import _combined


def _write_phase(directory: Path, name: str, raw: bytes, meta: dict) -> None:
    (directory / (name + ".bin")).write_bytes(raw)
    meta["sha256"] = hashlib.sha256(raw).hexdigest()
    (directory / (name + "-ranges.json")).write_text(json.dumps(meta))


def _manifest(directory: Path) -> None:
    observation = validate_combined_directory(directory, runtime="0x100000",
                                               base="0x140000000")
    before = json.loads((directory / "before.json").read_text())
    before.update(source_sha256=EXPECTED_SOURCE, tgm_sha256=R1_SHA)
    (directory / "before.json").write_text(json.dumps(before))
    (directory / "manifest.json").write_text(json.dumps(dict(
        source_sha256=EXPECTED_SOURCE, tgm_sha256=R1_SHA,
        configuration={"runtime": "0x100000", "base": "0x140000000"},
        observation=observation)))


def _source_fixture(directory: Path) -> None:
    _combined(directory)
    (directory / "before.json").write_text(json.dumps(dict(
        loaded_image_base="0x140000000",
        runtime_contacts={"runtime": "0x100000"})))
    inp = bytearray((directory / "terrain_input.bin").read_bytes())
    in_meta = json.loads((directory / "terrain_input-ranges.json").read_text())
    struct.pack_into("<d", inp, 168, 0.)
    struct.pack_into("<d", inp, 168 + 16, 0.)
    node = 1816
    for off, value in ((0, 0.), (8, 0.), (12, 6.), (20, 6.)):
        struct.pack_into("<f", inp, node + off, value)
    struct.pack_into("<I", inp, node + 24, 1)
    struct.pack_into("<I", inp, node + 28, 0)
    prim = node + 32
    struct.pack_into("<3I", inp, prim, 0, 1, 2)
    vertex = prim + 24
    for j, point in enumerate(((1., 2., 3.), (4., 5., 6.), (7., 8., 9.))):
        struct.pack_into("<3d", inp, vertex + j*64 + 24, *point)
    _write_phase(directory, "terrain_input", bytes(inp), in_meta)
    out = bytearray((directory / "terrain_output.bin").read_bytes())
    out_meta = json.loads((directory / "terrain_output-ranges.json").read_text())
    struct.pack_into("<Q", out, 16, 0x810000)
    out_meta["primitives"] = ["0x810000"]
    out_meta["ranges"][2]["address"] = "0x810000"
    _write_phase(directory, "terrain_output", bytes(out), out_meta)
    _manifest(directory)


class RegularTerrainComparisonTests(unittest.TestCase):
    def test_regular_pointer_replays_from_captured_arrays(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            _source_fixture(folder)
            result = compare(folder)
            self.assertEqual(result["status"], "exact")
            self.assertEqual(result["regular"]["source_primitive_indices"], (0,))
            self.assertEqual(result["regular"]["native_primitive_indices"], (0,))
            self.assertEqual(result["grid"]["status"], "visits_only_not_replayed")

    def test_valid_packet_can_expose_real_selection_divergence(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            _source_fixture(folder)
            raw = bytearray((folder / "terrain_input.bin").read_bytes())
            meta = json.loads((folder / "terrain_input-ranges.json").read_text())
            # Native packet remains one triangle; the source BVH root is now
            # strictly outside the recorded X/Z query interval.
            struct.pack_into("<f", raw, 1816, 7.)
            struct.pack_into("<f", raw, 1816 + 12, 8.)
            _write_phase(folder, "terrain_input", bytes(raw), meta)
            _manifest(folder)
            result = compare(folder)
            self.assertEqual(result["status"], "divergent")
            self.assertEqual(result["regular"]["first_difference"],
                             {"ordinal": 0, "source": None, "native": 0})

    def test_output_pointer_must_address_captured_primitive(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            _source_fixture(folder)
            raw = bytearray((folder / "terrain_output.bin").read_bytes())
            meta = json.loads((folder / "terrain_output-ranges.json").read_text())
            struct.pack_into("<Q", raw, 16, 0x810001)
            meta["primitives"] = ["0x810001"]
            meta["ranges"][2]["address"] = "0x810001"
            _write_phase(folder, "terrain_output", bytes(raw), meta)
            _manifest(folder)
            with self.assertRaisesRegex(ValueError, "outside captured primitive"):
                compare(folder)

    def test_native_output_must_match_input_vertex_allocation(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            _source_fixture(folder)
            raw = bytearray((folder / "terrain_input.bin").read_bytes())
            meta = json.loads((folder / "terrain_input-ranges.json").read_text())
            struct.pack_into("<d", raw, 1816 + 32 + 24 + 24, 1.5)
            _write_phase(folder, "terrain_input", bytes(raw), meta)
            _manifest(folder)
            with self.assertRaisesRegex(ValueError, "vertex differs"):
                compare(folder)


if __name__ == "__main__":
    unittest.main()
