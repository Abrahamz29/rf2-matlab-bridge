from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_collision_candidate_producer import grid_candidate,select_primitive


class GridCandidateTests(unittest.TestCase):
    def candidate(self,start=(.25,1.,.25),end=(.25,-1.,.25),**extra):
        args=dict(origin=(0.,0.,0.),edge_a=(1.,0.,0.),edge_b=(0.,0.,1.),normal_y=2.,
                  x_bounds=(0.,1.),z_bounds=(0.,1.),diagonal_sum=True,diagonal_threshold=1.,triangle_index=0)
        args.update(extra);return grid_candidate(start,end,**args)

    def test_plane_crossing_depth(self):
        r=self.candidate();self.assertEqual(r.point,(.25,0.,.25));self.assertEqual(r.normal,(0.,1.,0.))
        self.assertEqual((r.depth,r.plane_constant,r.segment_fraction),(1.,0.,.5))

    def test_oriented_crossing(self):
        self.assertIsNone(self.candidate((.25,-1.,.25),(.25,1.,.25)))

    def test_diagonal_partition_and_shared_boundary(self):
        self.assertIsNone(self.candidate(triangle_index=1))
        for tri in (0,1):self.assertIsNotNone(self.candidate((.5,1.,.5),(.5,-1.,.5),triangle_index=tri))
        self.assertIsNotNone(self.candidate(diagonal_sum=False,diagonal_threshold=0.))

    def test_cell_boundary_inclusive(self):
        self.assertIsNotNone(self.candidate((0.,1.,0.),(0.,-1.,0.)))
        self.assertIsNone(self.candidate((-.1,1.,0.),(-.1,-1.,0.)))

    def test_degenerate_explicit(self):
        with self.assertRaises(ValueError):self.candidate((0.,0.,0.),(1.,0.,0.))

    def test_primitive_lazy_order_and_ties(self):
        calls=[]
        def distance(p,point):calls.append(p);return {1:3.,2:2.,3:2.}[p]
        self.assertEqual(select_primitive(1,2,3,(0.,0.,0.),distance),2)
        self.assertEqual(calls,[1,2,3])
        calls.clear();self.assertEqual(select_primitive(1,1,1,(0.,0.,0.),distance),1)
        self.assertEqual(calls,[])

    def test_primitive_null_and_duplicate(self):
        calls=[]
        def distance(p,point):calls.append(p);return 1.
        self.assertEqual(select_primitive(0,0,3,(0.,0.,0.),distance),3)
        self.assertEqual(calls,[3])
        calls.clear();self.assertEqual(select_primitive(1,0,3,(0.,0.,0.),distance),1)
        self.assertEqual(calls,[1,3])


if __name__=='__main__':unittest.main()
