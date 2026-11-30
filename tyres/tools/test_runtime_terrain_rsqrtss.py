"""Same-host instruction and aac390 callback checks for the local oracle."""
from __future__ import annotations

import json
import math
from pathlib import Path
import shutil
import struct
import tempfile
import unittest

from tyres.reconstruction.runtime_terrain_distance import triangle_metric
from tyres.tools.runtime_terrain_rsqrtss import load_rsqrtss

HELPER = Path(__file__).resolve().parents[1] / "output/reconstruction/native/rf2_rsqrtss.dll"


@unittest.skipUnless(HELPER.exists(), "Build the local RSQRTSS helper")
class TerrainRsqrtssTests(unittest.TestCase):
    def test_actual_instruction_and_binary32_result(self):
        primitive = load_rsqrtss(HELPER)
        self.assertEqual(primitive(0.), math.inf)
        self.assertEqual(primitive(math.inf), 0.)
        self.assertTrue(math.isnan(primitive(-1.)))
        self.assertEqual(primitive.build_report["primitive_disassembly"].lower().count("rsqrtss"), 1)
        for value in (1., 2., 4., 25.):
            result = primitive(value)
            self.assertEqual(struct.unpack("<f", struct.pack("<f", result))[0], result)
            self.assertLess(abs(result * math.sqrt(value) - 1.), .0004)

    def test_prepared_triangle_defaults_to_verified_hardware(self):
        vertices = bytearray(3 * 0x40)
        for index, (x, z) in enumerate(((0., 0.), (1., 0.), (0., 1.))):
            struct.pack_into("<d", vertices, index * 0x40 + 0x18, x)
            struct.pack_into("<d", vertices, index * 0x40 + 0x28, z)
        triangle = struct.pack("<3I12x", 0, 1, 2)
        hardware = load_rsqrtss(HELPER)
        point = (.25, 0., .25)
        self.assertEqual(triangle_metric(bytes(vertices), triangle, point),
                         triangle_metric(bytes(vertices), triangle, point, rsqrtss=hardware))
        self.assertEqual(triangle_metric(bytes(vertices), triangle, point),
                         -.25 * hardware(1.))

    def test_changed_build_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "rf2_rsqrtss.dll"
            shutil.copyfile(HELPER, target)
            report = json.loads(HELPER.with_suffix(".build.json").read_text())
            report["output"] = str(target.resolve())
            report["compiler_sha256"] = "0" * 64
            target.with_suffix(".build.json").write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "provenance"):
                load_rsqrtss(target)


if __name__ == "__main__":
    unittest.main()
