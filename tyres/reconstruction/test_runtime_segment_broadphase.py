import unittest

from tyres.reconstruction.runtime_segment_broadphase import query_segment_bvh
from tyres.reconstruction.runtime_triangle_bvh import BvhNode


class SegmentBroadphaseTests(unittest.TestCase):
    def test_first_child_then_deferred_child_and_touching_bounds(self):
        nodes = (
            BvhNode((0., -1., 0.), (2., 1., 1.), 0, 64),
            BvhNode((0., -1., 0.), (1., 1., 1.), 2, 2),
            BvhNode((1., -1., 0.), (2., 1., 1.), 1, 0),
        )
        out = query_segment_bvh(nodes, 1., 0., 1., 1., segment_count=4)
        self.assertEqual(out['segment_indices'], (2, 3, 0))
        self.assertEqual(out['trace'], ((0, 'internal'), (1, 'leaf'), (2, 'leaf')))

    def test_strict_separation_and_binary32_boundary(self):
        nodes = (BvhNode((0., 0., 0.), (1., 1., 1.), 1, 0),)
        self.assertEqual(query_segment_bvh(nodes, 1.5, 0., 2., 1., segment_count=1)['segment_indices'], ())
        self.assertEqual(query_segment_bvh(nodes, 0., -2., 1., -1., segment_count=1)['segment_indices'], ())
        self.assertEqual(query_segment_bvh(nodes, 0., 0., 1., 1., segment_count=1)['segment_indices'], (0,))
        with self.assertRaises(ValueError):
            query_segment_bvh(nodes, 0.1, 0., 1., 1., segment_count=1)

    def test_z_separation_does_not_reject_x_y_overlap(self):
        nodes = (BvhNode((0., 0., 100.), (1., 1., 101.), 1, 0),)
        self.assertEqual(query_segment_bvh(nodes, 0., 0., 1., 1., segment_count=1)['segment_indices'], (0,))

    def test_malformed_tree_rejected(self):
        nodes = (BvhNode((0., 0., 0.), (1., 1., 1.), 0, 0),)
        with self.assertRaises(ValueError):
            query_segment_bvh(nodes, 0., 0., 1., 1.)


if __name__ == '__main__':
    unittest.main()
