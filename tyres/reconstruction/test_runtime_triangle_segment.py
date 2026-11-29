import unittest
from .runtime_triangle_segment import triangle_segment_candidate as candidate


class TriangleSegmentTests(unittest.TestCase):
    triangle=((0.,0.,0.),(1.,0.,0.),(0.,0.,1.))

    def test_ground_crossing(self):
        self.assertEqual(candidate(self.triangle,(.25,1.,.25),(.25,-.5,.25),118),
                         dict(pool_index=118,depth=.5,point=(.25,0.,.25),normal=(0.,1.,0.)))

    def test_all_three_edges_and_boundary(self):
        for x,z in ((-.1,.2),(.2,-.1),(.8,.8)):
            self.assertIsNone(candidate(self.triangle,(x,1.,z),(x,-1.,z),0))
        for x,z in ((0.,0.),(.5,.5),(0.,.5),(.5,0.)):
            self.assertIsNotNone(candidate(self.triangle,(x,1.,z),(x,-1.,z),0))

    def test_directional_plane_rejection(self):
        for y0,y1 in ((2.,1.),(-1.,-2.),(-1.,1.)):
            self.assertIsNone(candidate(self.triangle,(.2,y0,.2),(.2,y1,.2),0))

    def test_tilted_triangle(self):
        triangle=((0.,0.,0.),(0.,1.,0.),(0.,0.,1.))
        r=candidate(triangle,(-1.,.2,.2),(2.,.2,.2),42)
        self.assertEqual(r['normal'],(-1.,0.,0.))
        self.assertEqual(r['point'],(0.,.2,.2))
        self.assertEqual(r['depth'],2.)

    def test_invalid_degenerate_and_coplanar(self):
        with self.assertRaises(ValueError):candidate(((0.,0.,0.),)*3,(0.,1.,0.),(0.,-1.,0.),0)
        with self.assertRaises(ValueError):candidate(self.triangle,(.2,0.,.2),(.3,0.,.3),0)
        with self.assertRaises(ValueError):candidate(self.triangle,(.2,1.,.2),(.2,-1.,.2),65536)


if __name__=='__main__':unittest.main()
