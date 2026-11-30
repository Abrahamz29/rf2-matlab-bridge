"""Prepared terrain metric checks; no tTool or native binary execution."""
import math
import struct
import unittest

from tyres.reconstruction.runtime_collision_candidate_producer import select_primitive
from tyres.reconstruction.runtime_terrain_distance import distance_provider, triangle_metric


def _terrain(points):
    records = bytearray(0x40 * len(points))
    for index, (x, z) in enumerate(points):
        struct.pack_into("<d", records, index * 0x40 + 0x18, x)
        struct.pack_into("<d", records, index * 0x40 + 0x28, z)
    return bytes(records)


def _primitive(*ids):
    return struct.pack("<3I12x", *ids)


def _rounded_rsqrt(square):
    return struct.unpack("<f", struct.pack("<f", 1 / math.sqrt(square)))[0]


class TerrainMetricTests(unittest.TestCase):
    def setUp(self):
        self.vertices = _terrain([(0, 0), (1, 0), (0, 1)])
        self.triangle = _primitive(0, 1, 2)

    def test_signed_edge_metric_and_y_independence(self):
        operands = []

        def reciprocal(square):
            operands.append(square)
            return _rounded_rsqrt(square)

        inside = triangle_metric(self.vertices, self.triangle, (.25, 999, .25), rsqrtss=reciprocal)
        outside = triangle_metric(self.vertices, self.triangle, (-.1, -999, .25), rsqrtss=reciprocal)
        self.assertEqual(inside, -.25)
        self.assertEqual(outside, .1)
        self.assertEqual(operands, [1., 1., 2.] * 2)

    def test_primitive_order_changes_signed_edge_metric(self):
        reversed_triangle = _primitive(0, 2, 1)
        self.assertEqual(triangle_metric(self.vertices, reversed_triangle, (.25, 0, .25),
                                         rsqrtss=_rounded_rsqrt), .5 * _rounded_rsqrt(2.))

    def test_provider_with_lazy_native_selector(self):
        base = 0x100000
        records = self.triangle + _primitive(0, 2, 1)
        distance = distance_provider(self.vertices, records, base, rsqrtss=_rounded_rsqrt)
        self.assertEqual(select_primitive(base + 0x18, base, 0, (.25, 0, .25), distance), base)
        self.assertEqual(distance(base, (.25, 0, .25)), -.25)
        with self.assertRaisesRegex(ValueError, "identity"):
            distance(base + 1, (.25, 0, .25))

    def test_rejects_unpopulated_or_degenerate_geometry(self):
        with self.assertRaisesRegex(ValueError, "index"):
            triangle_metric(self.vertices, _primitive(0, 1, 3), (0, 0, 0), rsqrtss=_rounded_rsqrt)
        with self.assertRaisesRegex(ValueError, "edge"):
            triangle_metric(self.vertices, _primitive(0, 0, 2), (0, 0, 0), rsqrtss=_rounded_rsqrt)


if __name__ == "__main__":
    unittest.main()
