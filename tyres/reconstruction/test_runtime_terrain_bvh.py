"""Synthetic branch and bounds checks for the bounded aac590 regular path."""
import struct
import unittest

from .runtime_terrain_bvh import QueryBounds, select_regular_triangles


def node(min_x=-2., min_z=-2., max_x=2., max_z=2., *, count=0,
         child_or_first=0):
    raw = bytearray(32)
    for off, value in ((0, min_x), (8, min_z), (12, max_x), (20, max_z)):
        struct.pack_into("<f", raw, off, value)
    struct.pack_into("<I", raw, 24, count)
    struct.pack_into("<i", raw, 28, child_or_first)
    return bytes(raw)


def primitive(indices, flags=0):
    raw = bytearray(24)
    struct.pack_into("<3I", raw, 0, *indices)
    raw[12] = flags
    return bytes(raw)


def vertex(x, z):
    raw = bytearray(64)
    struct.pack_into("<d", raw, 24, x)
    struct.pack_into("<d", raw, 40, z)
    return bytes(raw)


class TerrainBvhTests(unittest.TestCase):
    def setUp(self):
        self.query = QueryBounds(-1., -1., 1., 1.)
        self.vertices = b"".join((vertex(0., 0.), vertex(0.5, 0.),
                                  vertex(0., 0.5), vertex(3., 3.),
                                  vertex(4., 3.), vertex(3., 4.)))

    def test_left_subtree_before_deferred_right(self):
        tree = b"".join((node(count=0, child_or_first=64),
                         node(count=1, child_or_first=1),
                         node(count=1, child_or_first=0)))
        primitives = primitive((0, 1, 2)) + primitive((0, 2, 1))
        out = select_regular_triangles(tree, primitives, self.vertices, self.query)
        self.assertEqual((1, 0), out.regular_primitive_indices)
        self.assertEqual((0, 1, 2), out.visited_nodes)

    def test_strict_node_overlap_and_triangle_interval(self):
        touching = node(min_x=1., min_z=-1., max_x=2., max_z=1.,
                        count=1, child_or_first=0)
        outside = node(min_x=1.0000001192092896, min_z=-1., max_x=2., max_z=1.,
                       count=1, child_or_first=0)
        tri = primitive((0, 1, 2))
        vertices = vertex(1., 0.) + vertex(2., 0.) + vertex(1., 0.5)
        self.assertEqual((0,), select_regular_triangles(touching, tri,
                         vertices, self.query).regular_primitive_indices)
        self.assertEqual((), select_regular_triangles(outside, tri,
                         vertices, self.query).regular_primitive_indices)

    def test_flags_and_grid_visits_are_separate(self):
        tree = node(count=3, child_or_first=0)
        primitives = (primitive((0, 1, 2), 0x60) +
                      primitive((3, 4, 5), 0x68) +
                      primitive((0, 1, 2)))
        out = select_regular_triangles(tree, primitives, self.vertices, self.query)
        self.assertEqual((2,), out.regular_primitive_indices)
        self.assertEqual((1,), out.grid_primitive_visits)

    def test_triangle_rejected_when_all_vertices_outside_axis(self):
        tri = primitive((3, 4, 5))
        out = select_regular_triangles(node(count=1), tri,
                                       self.vertices, self.query)
        self.assertEqual((), out.regular_primitive_indices)

    def test_invalid_child_and_vertex_bounds_rejected(self):
        tri = primitive((0, 1, 999))
        with self.assertRaisesRegex(ValueError, "vertex outside"):
            select_regular_triangles(node(count=1), tri,
                                     self.vertices, self.query)
        with self.assertRaisesRegex(ValueError, "child outside"):
            select_regular_triangles(node(count=0, child_or_first=96), tri,
                                     self.vertices, self.query)

    def test_repeated_relative_child_rejected(self):
        tree = node(count=0, child_or_first=32) + node(count=1)
        with self.assertRaisesRegex(ValueError, "repeated"):
            select_regular_triangles(tree, primitive((0, 1, 2)),
                                     self.vertices, self.query)

    def test_query_requires_native_float32_bounds(self):
        with self.assertRaisesRegex(ValueError, "binary32"):
            QueryBounds(0.1, -1., 1., 1.)


if __name__ == "__main__":
    unittest.main()
