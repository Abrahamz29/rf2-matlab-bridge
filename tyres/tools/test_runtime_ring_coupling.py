from dataclasses import replace
from pathlib import Path
import math
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_ring_coupling import CoupledBody,ring_body_coupling

IDENTITY=(1.,0.,0.,0.,1.,0.,0.,0.,1.)


class RingCouplingTests(unittest.TestCase):
    def fixture(self):
        b=CoupledBody((0.,)*3,(0.,)*3,IDENTITY,(0.,)*3,(1.,2.,3.),(4.,5.,6.))
        args=dict(dt=.01,coefficients12=(0.,)*12,stiffness6=(1.,)*6,damping6=(0.,)*6,
                  sector_heat=(10.,)*8,previous_damping_power=7.)
        return b,args

    def test_null_body_preserves_all(self):
        b,a=self.fixture();r=ring_body_coupling(b,None,**a)
        self.assertEqual(r.ring,b);self.assertEqual(r.damping_power,7.)
        self.assertEqual(r.sector_heat,(10.,)*8)

    def test_equal_pose_zero_relative_motion(self):
        b,a=self.fixture();a['coefficients12']=(1.,)*12
        r=ring_body_coupling(b,b,**a)
        self.assertEqual((r.ring,r.body),(b,b));self.assertEqual(r.damping_power,0.)

    def test_axial_spring_action_reaction(self):
        b,a=self.fixture();k=[0.]*12;k[0]=20.;a['coefficients12']=k
        ring=replace(b,position=(.25,0.,0.));r=ring_body_coupling(ring,b,**a)
        self.assertEqual(r.world_force,(5.,0.,0.))
        self.assertEqual(r.ring.force,(-4.,2.,3.));self.assertEqual(r.body.force,(6.,2.,3.))
        self.assertEqual(r.ring.position,ring.position)

    def test_damping_energy_per_sector_not_divided(self):
        b,a=self.fixture();a['damping6']=(2.,3.,4.,5.,6.,7.)
        ring=replace(b,velocity=(1.,2.,3.),angular_velocity=(2.,1.,0.))
        r=ring_body_coupling(ring,b,**a)
        self.assertEqual(r.local_force,(2.,6.,12.));self.assertEqual(r.local_torque,(10.,6.,0.))
        self.assertEqual(r.damping_power,76.)
        self.assertEqual(r.sector_heat,(10.76,)*8)

    def test_lever_arm_native_sign(self):
        b,a=self.fixture();a['damping6']=(0.,2.,0.,0.,0.,0.)
        ring=replace(b,position=(3.,0.,0.),velocity=(0.,1.,0.))
        r=ring_body_coupling(ring,b,**a)
        self.assertEqual(r.world_force,(0.,2.,0.))
        self.assertEqual(r.ring.torque,(4.,5.,12.))

    def test_halfturn_fallback_axis(self):
        b,a=self.fixture();ring=replace(b,orientation=(1.,0.,0.,0.,-1.,0.,0.,0.,-1.))
        r=ring_body_coupling(ring,b,**a)
        self.assertEqual(r.rotation_vector,(math.pi,0.,0.))

    def test_reject_unquantized_lookup(self):
        b,a=self.fixture();a['coefficients12']=(.1,)*12
        with self.assertRaises(ValueError):ring_body_coupling(b,b,**a)

    def test_rotated_body_projects_force_back(self):
        b,a=self.fixture();b=replace(b,orientation=(0.,-1.,0.,1.,0.,0.,0.,0.,1.))
        a['coefficients12']=(2.,0.,0.,0.,0.,0.,0.,0.,0.,0.,0.,0.)
        ring=replace(b,position=(0.,3.,0.))
        r=ring_body_coupling(ring,b,**a)
        self.assertEqual(r.local_force,(6.,0.,0.))
        self.assertEqual(r.world_force,(0.,6.,0.))

    def test_every_cross_coefficient_and_sign(self):
        b,a=self.fixture()
        # Quarter turn yields rotation(+pi/2,0,0); cycle axes for y/z.
        rotations=((1.,0.,0.,0.,0.,-1.,0.,1.,0.),
                   (0.,0.,1.,0.,1.,0.,-1.,0.,0.),
                   (0.,-1.,0.,1.,0.,0.,0.,0.,1.))
        cases=[(0,0,0,2.),(1,0,0,math.pi/2),(2,1,1,3.),(3,1,2,-3.),
               (4,1,1,math.pi/2),(5,1,2,-math.pi/2),
               (6,0,3,2.),(7,0,3,math.pi/2),(8,1,4,3.),(9,1,5,-3.),
               (10,1,4,math.pi/2),(11,1,5,-math.pi/2)]
        for coefficient,axis,output,expected in cases:
            with self.subTest(coefficient=coefficient):
                k=[0.]*12;k[coefficient]=1.;a['coefficients12']=k
                ring=replace(b,position=(2.,3.,5.),orientation=rotations[axis])
                r=ring_body_coupling(ring,b,**a)
                self.assertEqual((r.local_force+r.local_torque)[output],expected)

    def test_power_keeps_angular_and_linear_groups(self):
        b,a=self.fixture();a['damping6']=(1.,1.,1.,1e16,-1e16,1.)
        ring=replace(b,velocity=(1.,1.,1.),angular_velocity=(1.,1.,1.))
        r=ring_body_coupling(ring,b,**a)
        self.assertEqual(r.damping_power,4.)
        # Cross-group flattening would lose the linear subtotal in other orders.
        self.assertNotEqual((1e16+3.)-1e16+1.,r.damping_power)


if __name__=='__main__':unittest.main()
