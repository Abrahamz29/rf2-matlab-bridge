import struct
import unittest

from tyres.reconstruction.runtime_grid_row_broadphase import query_grid_rows
from tyres.reconstruction.runtime_triangle_bvh import BvhNode


def _grid():
    return tuple((float(row), float(row + column), float(column))
                 for row in range(7) for column in range(7))


def _segments():
    segments = [(0., 0., -2., 0., 0., -1.)] * 504
    segments[0] = (0., 0., 0., 0., 0., 1.)
    segments[1] = (0., 0., 2.5, 0., 0., 3.5)
    segments[2] = (0., 0., 5., 0., 0., 6.)
    return tuple(segments)


class GridRowBroadphaseTests(unittest.TestCase):
    def test_six_query_boxes_and_ordered_buckets(self):
        nodes = (BvhNode((0., -5., 0.), (6., 20., 6.), 3, 0),)
        rows = query_grid_rows(_grid(), nodes, _segments(), inverse_spacing=1.)
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[0].low, (0., 0., 0.))
        self.assertEqual(rows[0].high, (1., 7., 6.))
        self.assertEqual(rows[5].low, (5., 5., 0.))
        self.assertEqual(rows[5].high, (6., 12., 6.))
        self.assertEqual(rows[0].segment_indices, (0, 1, 2))
        self.assertEqual(rows[0].buckets[0], (0,))
        self.assertEqual(rows[0].buckets[2], (1,))
        self.assertEqual(rows[0].buckets[5], (2,))
        self.assertEqual(rows[5].buckets[0], (0,))

    def test_binary32_query_rounding_precedes_bvh(self):
        grid = list(_grid())
        grid[0] = (0.1, 0.2, 0.3)
        nodes = (BvhNode((0., -5., 0.), (6., 20., 6.), 3, 0),)
        rows = query_grid_rows(grid, nodes, _segments(), inverse_spacing=1.)
        f32 = lambda x: struct.unpack('<f', struct.pack('<f', x))[0]
        self.assertEqual(rows[0].low, (f32(0.1), f32(0.2), f32(0.3)))

    def test_unavailable_height_rejects_root_despite_x_z_overlap(self):
        grid = tuple((x, -1e17, z) for x, _, z in _grid())
        nodes = (BvhNode((0., -1., 0.), (6., 1., 6.), 1, 0),)
        rows = query_grid_rows(grid, nodes, _segments(), inverse_spacing=1.)
        self.assertTrue(all(not row.segment_indices for row in rows))

    def test_each_x_row_queries_same_updated_tree_separately(self):
        nodes = (
            BvhNode((0., -5., 0.), (6., 20., 6.), 0, 64),
            BvhNode((0., -5., 0.), (1., 20., 6.), 1, 0),
            BvhNode((5., -5., 0.), (6., 20., 6.), 1, 2),
        )
        rows = query_grid_rows(_grid(), nodes, _segments(), inverse_spacing=1.)
        self.assertEqual(rows[0].segment_indices, (0,))
        self.assertEqual(rows[2].segment_indices, ())
        self.assertEqual(rows[5].segment_indices, (2,))
        self.assertEqual(rows[5].buckets[5], (2,))

    def test_malformed_input_rejected(self):
        with self.assertRaises(ValueError):
            query_grid_rows(_grid()[:-1], (), _segments(), inverse_spacing=1.)


if __name__ == '__main__':
    unittest.main()
