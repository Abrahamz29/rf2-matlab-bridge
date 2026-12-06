import hashlib
from importlib.util import find_spec
import math
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

HAS_NUMPY = find_spec("numpy") is not None
if HAS_NUMPY:
    from tyres.tools.tyre_build_patch_binary_state import fits, read_payload, unpack_state, write_payload


@unittest.skipUnless(sys.byteorder == "little", "The writer uses little-endian arrays")
@unittest.skipUnless(HAS_NUMPY, "The Ultra-Fast pipeline requires NumPy")
class TestBinaryPatchState(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "state.bin"
        xyz = struct.pack("<3d", -0., math.ulp(0.), 1.2345678901234567)
        self.state = SimpleNamespace(
            masses=(1.,), group_cells=(1, 0, 0, 0, 0, 0, 0, 0), position_bytes=xyz,
            velocity_bytes=xyz, force_bytes=xyz, rotation_bytes=bytes(90 * 8), ramp=1.,
            step_counter=99, damping=.99, plane_offset=-0., patch_force=(0., -0.), width_parameter=1.,
        )

    def write(self):
        return write_payload(self.path, self.state, 100, {"tgm_sha256": "a" * 64},
                             settings_sha=lambda _: "b" * 64)

    def test_roundtrip_preserves_dynamic_words(self):
        self.assertTrue(fits(self.state))
        digest = self.write()
        header, blocks = read_payload(self.path, expected_sha=digest)
        restored = unpack_state(header, blocks)
        self.assertEqual(bytes(blocks["positions"]), self.state.position_bytes)
        self.assertEqual(bytes(blocks["forces"]), self.state.force_bytes)
        self.assertEqual(bytes(blocks["bulk_rotations"]), self.state.rotation_bytes)
        self.assertEqual(header["settings_sha256"], "b" * 64)
        self.assertEqual(struct.pack("<d", restored["plane_offset"]), struct.pack("<d", -0.))
        self.assertEqual(tuple(map(len, restored["bulk_rotations"])), self.state.group_cells)

    def test_changed_or_truncated_payload_is_rejected(self):
        digest = self.write()
        data = self.path.read_bytes()[:-1]
        self.path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "digest differs"):
            read_payload(self.path, expected_sha=digest)
        with self.assertRaisesRegex(ValueError, "array lengths"):
            read_payload(self.path, expected_sha=hashlib.sha256(data).hexdigest())

    def test_nonfinite_data_is_rejected_before_publication(self):
        self.state.force_bytes = struct.pack("<3d", 0., math.nan, 0.)
        with self.assertRaisesRegex(ValueError, "Nonfinite"):
            self.write()
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
