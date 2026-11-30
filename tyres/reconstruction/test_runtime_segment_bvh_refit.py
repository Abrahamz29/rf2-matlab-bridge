"""Finite topology and AABB checks for the updated segment-tree boundary."""
import unittest

from .runtime_segment_bvh_refit import refit_segment_bvh, node_bytes
from .runtime_triangle_bvh import BvhNode


ZERO = (0.0, 0.0, 0.0)


class RefitSegmentBvhTest(unittest.TestCase):
    def test_two_leaves_and_parent(self):
        topology = (BvhNode(ZERO, ZERO, 0, 64),
                    BvhNode(ZERO, ZERO, 1, 0),
                    BvhNode(ZERO, ZERO, 1, 1))
        segments = (((0.0, 1.0, -1.0), (2.0, 3.0, 4.0)),
                    ((-3.0, 5.0, 0.0), (-1.0, 6.0, 7.0)))
        nodes = refit_segment_bvh(topology, segments)
        self.assertEqual((nodes[0].low, nodes[0].high),
                         ((-3.0, 1.0, -1.0), (2.0, 6.0, 7.0)))
        self.assertEqual(len(node_bytes(nodes)), 96)

    def test_repeated_segment_slot_is_rejected(self):
        topology = (BvhNode(ZERO, ZERO, 0, 64),
                    BvhNode(ZERO, ZERO, 1, 0),
                    BvhNode(ZERO, ZERO, 1, 0))
        segments = (((0.0, 0.0, 0.0), (1.0, 1.0, 1.0)),)
        with self.assertRaisesRegex(ValueError, 'Repeated segment slot'):
            refit_segment_bvh(topology, segments)


if __name__ == '__main__':
    unittest.main()
