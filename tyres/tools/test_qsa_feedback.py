import math
import unittest
from tyres.reconstruction.qsa_feedback import feedback_prepare, native_acos_unit_interval


class FeedbackTests(unittest.TestCase):
    def fixture(self):
        p=[(100,100,100)]*28; v=[(100,100,100)]*28; m=[1]*28
        p[7]=(2,0,10); p[8]=(6,0,14); m[8]=3
        v[7]=(1,0,2); v[8]=(3,0,6)
        return p,v,m,[-1,-1,-.95,-.5,-.4,-.2,-.1]

    def test_feedback_first_sector_outer_layer_and_strict_cutoff(self):
        r=feedback_prepare(*self.fixture(),layers=2,sections=2,target_x=6,target_z=14,width_parameter=4)
        self.assertEqual(r.mean_position,(5,13))
        self.assertEqual(r.mean_velocity,(2.5,5))
        self.assertEqual(r.patch_force,(9993750,9987500))
        self.assertFalse(r.automatic_width)

    def test_zero_target_keeps_existing_load(self):
        r=feedback_prepare(*self.fixture(),layers=2,sections=2,patch_force=(7,8),width_parameter=4)
        self.assertEqual(r.patch_force,(7,8))
        self.assertEqual(r.mean_position,(None,None))

    def test_updated_zero_load_prevents_auto_width(self):
        p,v,m,g=self.fixture()
        v=[(0,0,0)]*len(v)
        r=feedback_prepare(p,v,m,g,layers=2,sections=2,target_x=5,patch_force=(9,0))
        self.assertEqual(r.patch_force,(0,0))
        self.assertFalse(r.automatic_width)
        self.assertEqual(r.width_parameter,0)

    def test_auto_width_central_window_and_limits(self):
        p=[(0,0,0)]*924;v=p;m=[1]*924;g=[-9,-8,-7,-.5,-.4,-8,-9]
        kwargs=dict(layers=1,sections=132,patch_force=(1,0))
        r=feedback_prepare(p,v,m,g,plane_offset=-.4,**kwargs)
        self.assertEqual(r.central_radius,.5)
        self.assertEqual(r.angle_argument,1-((-.5+.4)*.41)/-.5)
        self.assertAlmostEqual(r.width_parameter,-math.acos(r.angle_argument)*2*132/(2*math.pi),places=13)
        lo=feedback_prepare(p,v,m,g,plane_offset=-.5,**kwargs)
        self.assertEqual(lo.width_parameter,-2)
        hi=feedback_prepare(p,v,m,g,plane_offset=1,**kwargs)
        self.assertEqual(hi.width_parameter,-33)
        repeated=feedback_prepare(p,v,m,g,plane_offset=-.4,width_parameter=-2,**kwargs)
        self.assertEqual(repeated.width_parameter,r.width_parameter)

    def test_ieee_empty_mean_and_zero_radius(self):
        r=feedback_prepare([(0,0,0)]*8,[(0,0,0)]*8,[1]*8,[0],layers=1,sections=8,target_x=1)
        self.assertTrue(math.isnan(r.patch_force[0]))
        self.assertTrue(math.isnan(r.mean_position[0]))
        self.assertEqual(r.angle_argument,0)
        self.assertEqual(r.width_parameter,-2)

    def test_native_acos_branches(self):
        for x in (0,2**-57,2**-56,.1,.499999,.5,.9,1-2**-52,1):
            self.assertLessEqual(abs(native_acos_unit_interval(x)-math.acos(x)),3e-16)
        self.assertEqual(native_acos_unit_interval(1),0)
        for x in (-.1,1.1,math.nan):
            with self.assertRaises(ValueError): native_acos_unit_interval(x)


if __name__=='__main__': unittest.main()
