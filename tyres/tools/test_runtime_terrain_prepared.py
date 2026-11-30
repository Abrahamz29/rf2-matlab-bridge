"""Checks composition of bounded prepared-input terrain stages."""
import struct
import unittest

from tyres.reconstruction.runtime_terrain_bvh import QueryBounds
from tyres.reconstruction.runtime_terrain_prepared import select_prepared_terrain


class PreparedTerrainTests(unittest.TestCase):
    def test_grid_visit_and_ordinary_triangle_share_bvh_order(self):
        nodes = bytearray(32)
        struct.pack_into("<f", nodes, 0, -1.0)
        struct.pack_into("<f", nodes, 8, -1.0)
        struct.pack_into("<f", nodes, 12, 1.0)
        struct.pack_into("<f", nodes, 20, 1.0)
        struct.pack_into("<I", nodes, 24, 2)
        primitives = bytearray(48)
        for index in range(2):
            struct.pack_into("<3I", primitives, index * 24, 0, 1, 2)
        primitives[12] = 8
        vertices = bytearray(3 * 64)
        for index, (x, y, z) in enumerate(((0.0, 0.0, 0.0),
                                            (1.0, 0.0, 0.0),
                                            (0.0, 0.0, 1.0))):
            struct.pack_into("<3d", vertices, index * 64 + 24, x, y, z)
        positions = tuple((x / 6, 5.0, z / 6)
                          for x in range(7) for z in range(7))
        result = select_prepared_terrain(
            bytes(nodes), bytes(primitives), bytes(vertices),
            struct.pack("<f", 0.0), QueryBounds(0.0, 0.0, 1.0, 1.0),
            positions, 10.0, 0.0, 0.0, 1 / 6, lambda x: 1 / x,
        )
        self.assertEqual(result.traversal.visited_nodes, (0,))
        self.assertEqual(result.traversal.grid_primitive_visits, (0,))
        self.assertEqual(result.traversal.regular_primitive_indices, (1,))
        self.assertEqual(result.grid.primitive_indices[0], 0)
        self.assertEqual(result.grid.positions_xyz[0], (0.0, 0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
