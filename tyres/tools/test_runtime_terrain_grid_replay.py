"""Bounded synthetic checks for the composed special-grid replay."""
import struct
import unittest

from tyres.reconstruction.runtime_terrain_grid_replay import replay_grid_visits


def fixture():
    vertices = bytearray(6 * 64)
    for offset, (x, y, z) in enumerate((
        (0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0),
        (0.0, -1.0, 0.0), (1.0, -1.0, 0.0), (0.0, -1.0, 1.0),
    )):
        struct.pack_into("<3d", vertices, 64 * offset + 24, x, y, z)
    primitives = bytearray(3 * 24)
    for index, ids in enumerate(((0, 1, 2), (3, 4, 5), (0, 1, 2))):
        struct.pack_into("<3I", primitives, 24 * index, *ids)
        primitives[24 * index + 12] = 8
    positions = tuple((x / 6, 123.0, z / 6)
                      for x in range(7) for z in range(7))
    return bytes(primitives), bytes(vertices), struct.pack("<f", 0.0), positions


class ReplayTests(unittest.TestCase):
    def test_closer_surface_replaces_previous_visit(self):
        primitives, vertices, material, positions = fixture()
        result = replay_grid_visits(
            (1, 0), primitives, vertices, material, positions,
            10.0, 0.0, 0.0, 1 / 6, lambda value: 1 / value,
        )
        self.assertEqual(result.positions_xyz[0], (0.0, 0.0, 0.0))
        self.assertEqual(result.primitive_indices[0], 0)
        self.assertIsNone(result.primitive_indices[48])
        self.assertEqual(result.positions_xyz[48], positions[48])

    def test_equal_height_keeps_first_primitive(self):
        primitives, vertices, material, positions = fixture()
        result = replay_grid_visits(
            (0, 2), primitives, vertices, material, positions,
            10.0, 0.0, 0.0, 1 / 6, lambda value: 1 / value,
        )
        self.assertEqual(result.primitive_indices[0], 0)

    def test_out_of_range_vertex_rejected(self):
        primitives, vertices, material, positions = fixture()
        broken = bytearray(primitives)
        struct.pack_into("<I", broken, 0, 99)
        with self.assertRaises(ValueError):
            replay_grid_visits(
                (0,), bytes(broken), vertices, material, positions,
                10.0, 0.0, 0.0, 1 / 6, lambda value: 1 / value,
            )


if __name__ == "__main__":
    unittest.main()
