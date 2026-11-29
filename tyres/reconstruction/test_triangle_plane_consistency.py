import unittest
from .triangle_plane_consistency import triangle_plane,candidate_plane_checks


class TrianglePlaneTests(unittest.TestCase):
    def test_observed_ground_triangle(self):
        v=((1e7,0.,1e7),(-1e7,0.,1e7),(-1e7,0.,-1e7))
        self.assertEqual(triangle_plane(v),((0.,1.,0.),0.))
        r=candidate_plane_checks(v,[dict(pool_index=1,point=(1.,.01,2.),normal=(0.,1.,0.),depth=.2)])
        self.assertEqual(r['rows'][0]['plane_residual'],.01)
        self.assertEqual(r['rows'][0]['unoriented_normal_error'],0.)

    def test_reverse_normal_is_same_plane(self):
        v=((0.,0.,0.),(1.,0.,0.),(0.,0.,1.))
        r=candidate_plane_checks(v,[dict(pool_index=0,point=(.1,0.,.2),normal=(0.,-1.,0.),depth=.1)])
        self.assertEqual(r['rows'][0]['unoriented_normal_error'],0.)

    def test_degenerate_rejected(self):
        with self.assertRaises(ValueError):triangle_plane(((0.,0.,0.),)*3)


if __name__=='__main__':unittest.main()
