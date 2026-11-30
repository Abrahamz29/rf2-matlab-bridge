"""Focused same-host checks for the local R1 terrain RCPS S primitive."""
from __future__ import annotations

import json
import math
from pathlib import Path
import shutil
import struct
import tempfile
import unittest

from tyres.tools.runtime_terrain_grid_static import special_triangle_height
from tyres.tools.runtime_terrain_rcpss import load_rcpss

HELPER = Path(__file__).resolve().parents[1] / "output/reconstruction/native/rf2_rcpss.dll"


@unittest.skipUnless(HELPER.exists(), "Build the local RCPS S helper")
class TerrainRcpssTests(unittest.TestCase):
    def test_actual_instruction_and_float32_result(self):
        rcpss = load_rcpss(HELPER)
        self.assertEqual(rcpss(0.0), math.inf)
        self.assertEqual(rcpss(math.inf), 0.0)
        self.assertEqual(rcpss.build_report["primitive_disassembly"].lower().count("rcpss"), 1)
        for value in (0.5, 1.0, 1.000001, 2.0, 4.0):
            result = rcpss(value)
            self.assertEqual(struct.unpack("<f", struct.pack("<f", result))[0], result)
            self.assertLess(abs(result * value - 1.0), 0.0004)
            self.assertEqual(rcpss(value), result)

    def test_triangle_callback_uses_hardware_approximation(self):
        rcpss = load_rcpss(HELPER)
        vertices = ((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
        kwargs = dict(vertices=vertices, sample_x=0.25, sample_z=0.25,
                      query_y=1.0, coefficients=(16, 32, -8), material_height=0.0)
        hardware = special_triangle_height(**kwargs, reciprocal_ss=rcpss)
        exact = special_triangle_height(**kwargs, reciprocal_ss=lambda x: 1.0 / x)
        self.assertTrue(math.isfinite(hardware))
        self.assertNotEqual(hardware, exact)

    def test_changed_build_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "rf2_rcpss.dll"
            shutil.copyfile(HELPER, target)
            report = json.loads(HELPER.with_suffix(".build.json").read_text())
            report["output"] = str(target.resolve())
            report["compiler_sha256"] = "0" * 64
            target.with_suffix(".build.json").write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "provenance"):
                load_rcpss(target)


if __name__ == "__main__":
    unittest.main()
