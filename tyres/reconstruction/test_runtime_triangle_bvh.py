import struct
import unittest

from .runtime_triangle_bvh import BvhNode,candidates_from_bvh,decode_nodes,traverse_triangle_bvh


FLAT=((0.,0.,0.),(1.,0.,0.),(0.,0.,1.))
TILTED=((0.,0.,0.),(1.,1.,0.),(0.,0.,1.))  # normal (-1,+1,0)


class TriangleBvhTests(unittest.TestCase):
    def test_first_child_then_deferred_second(self):
        nodes=(BvhNode((0.,-1.,0.),(1.,1.,1.),0,3*32),
               BvhNode((0.,-1.,0.),(.5,1.,1.),1,7),
               BvhNode((0.,-1.,0.),(1.,1.,1.),1,99),
               BvhNode((.5,-1.,0.),(1.,1.,1.),2,9))
        result=traverse_triangle_bvh(FLAT,nodes)
        self.assertEqual(result['segment_indices'],(7,9,10))
        self.assertEqual(result['trace'],((0,'internal'),(1,'leaf'),(3,'leaf')))

    def test_six_axis_aabb_rejections(self):
        bounds=((0.,0.,0.),(1.,0.,1.))
        for axis in range(3):
            for low_side in (False,True):
                low=list(bounds[0]);high=list(bounds[1])
                if low_side:low[axis]=high[axis]=-2.
                else:low[axis]=high[axis]=2.
                result=traverse_triangle_bvh(FLAT,(BvhNode(tuple(low),tuple(high),1,0),))
                self.assertEqual(result['trace'],((0,'aabb_reject'),))

    def test_internal_plane_min_and_max_rejections(self):
        above=BvhNode((0.,.8,0.),(.1,.9,1.),0,32)
        below=BvhNode((.8,0.,0.),(.9,.1,1.),0,32)
        self.assertEqual(traverse_triangle_bvh(TILTED,(above,))['trace'],((0,'plane_min_reject'),))
        self.assertEqual(traverse_triangle_bvh(TILTED,(below,))['trace'],((0,'plane_max_reject'),))

    def test_leaf_bypasses_internal_plane_interval(self):
        # Same off-plane bounds as above; a leaf reaches segment testing.
        node=BvhNode((0.,.8,0.),(.1,.9,1.),1,4)
        self.assertEqual(traverse_triangle_bvh(TILTED,(node,))['segment_indices'],(4,))

    def test_triangle_bounds_round_to_float32_before_aabb(self):
        rounded=struct.unpack('<f',struct.pack('<f',.3))[0]
        node=BvhNode((rounded,0.,0.),(rounded,0.,1.),1,2)
        triangle=((0.,0.,0.),(.3,0.,0.),(0.,0.,1.))
        self.assertEqual(traverse_triangle_bvh(triangle,(node,))['segment_indices'],(2,))

    def test_decode_layout_and_bad_children(self):
        raw=struct.pack('<6fII',0.,-1.,0.,1.,1.,1.,0,64)
        raw+=struct.pack('<6fII',0.,-1.,0.,1.,1.,1.,1,3)
        raw+=struct.pack('<6fII',0.,-1.,0.,1.,1.,1.,1,4)
        nodes=decode_nodes(raw,3)
        self.assertEqual(traverse_triangle_bvh(FLAT,nodes)['segment_indices'],(3,4))
        with self.assertRaisesRegex(ValueError,'Child outside'):
            traverse_triangle_bvh(FLAT,(BvhNode((0.,-1.,0.),(1.,1.,1.),0,96),))
        with self.assertRaisesRegex(ValueError,'Leaf segment range'):
            traverse_triangle_bvh(FLAT,(BvhNode((0.,-1.,0.),(1.,1.,1.),2,503),))
        with self.assertRaisesRegex(ValueError,'node array'):
            decode_nodes(raw[:-1],3)

    def test_composes_leaf_kernel_in_tree_order(self):
        nodes=(BvhNode((0.,-1.,0.),(1.,1.,1.),0,64),
               BvhNode((0.,-1.,0.),(1.,1.,1.),1,0),
               BvhNode((0.,-1.,0.),(1.,1.,1.),1,1))
        segments=(((.2,1.,.2),(.2,-1.,.2)),((.3,1.,.3),(.3,-1.,.3)))
        result=candidates_from_bvh(FLAT,nodes,segments,(118,125))
        self.assertEqual([c['pool_index'] for c in result['candidates']],[118,125])
        self.assertEqual([c['depth'] for c in result['candidates']],[1.,1.])


if __name__=='__main__':unittest.main()
