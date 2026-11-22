from dataclasses import replace
from pathlib import Path
import math
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_rigid_ring import RigidRingState,impulse_step,drift_step,rigid_ring_step


def state():
    return RigidRingState((0.,)*3,(0.,)*3,(1.,0.,0.,0.,1.,0.,0.,0.,1.),
                          (0.,)*3,(0.,)*3,.5,(2.,2.,2.),(.5,.5,.5),(.5,0.,.5,0.,0.,.5),0)


class RigidRingTests(unittest.TestCase):
    def test_impulse_linear_and_angular(self):
        out=impulse_step(state(),.25,(8.,4.,-8.),(4.,8.,12.))
        self.assertEqual(out.velocity,(1.,.5,-1.))
        self.assertEqual(out.momentum,(1.,2.,3.))
        self.assertEqual(out.angular_velocity,(.5,1.,1.5))

    def test_translation_without_rotation(self):
        s=replace(state(),velocity=(2.,-1.,3.));out=drift_step(s,.25)
        self.assertEqual(out.position,(.5,-.25,.75))
        self.assertEqual(out.orientation,s.orientation);self.assertEqual(out.rotation_counter,0)

    def test_semimplicit_order(self):
        out=rigid_ring_step(state(),.5,(4.,0.,0.),(0.,0.,0.))
        self.assertEqual(out.velocity,(1.,0.,0.));self.assertEqual(out.position,(.5,0.,0.))

    def test_isotropic_rotation_small_polynomial(self):
        s=replace(state(),angular_velocity=(0.,0.,1.),momentum=(0.,0.,2.))
        out=drift_step(s,.01)
        self.assertAlmostEqual(out.orientation[0],math.cos(.01),places=15)
        self.assertAlmostEqual(out.orientation[3],math.sin(.01),places=15)
        self.assertEqual(out.rotation_counter,0xffffffff)
        self.assertEqual(out.momentum,(0.,0.,2.))

    def test_periodic_repair_count_and_identity_limit(self):
        s=replace(state(),angular_velocity=(0.,0.,1.),momentum=(0.,0.,2.),rotation_counter=1)
        out=drift_step(s,0.)
        self.assertEqual(out.rotation_counter,0);self.assertEqual(out.orientation,s.orientation)

    def test_general_angle_injected_trig(self):
        calls=[]
        def sine(x):calls.append(('sin',x));return math.sin(x)
        def cosine(x):calls.append(('cos',x));return math.cos(x)
        s=replace(state(),angular_velocity=(0.,0.,1.),momentum=(0.,0.,2.))
        out=drift_step(s,.1,sin=sine,cos=cosine)
        self.assertEqual(calls,[('sin',.1),('cos',.1)])
        self.assertEqual(out.orientation[3],math.sin(.1))

    def test_anisotropic_principal_axis_no_precession(self):
        s=replace(state(),principal_inertia=(2.,4.,8.),inverse_principal_inertia=(.5,.25,.125),
                  inverse_world_inertia=(.5,0.,.25,0.,0.,.125),angular_velocity=(1.,0.,0.),momentum=(2.,0.,0.))
        out=drift_step(s,.01)
        self.assertEqual(out.momentum,(2.,0.,0.));self.assertEqual(out.angular_velocity,(1.,0.,0.))

    def test_nonprincipal_second_order_cross_sign(self):
        # I=(1,2,3),w=(1,1,0): c=(0,0,1),a=(0,0,1/3).
        # a cross L + w cross c=(1/3,-2/3,0), so J*b+a cross w=0.
        s=replace(state(),principal_inertia=(1.,2.,3.),inverse_principal_inertia=(1.,.5,1./3.),
                  inverse_world_inertia=(1.,0.,.5,0.,0.,1./3.),angular_velocity=(1.,1.,0.),momentum=(1.,2.,0.))
        dt=.01;out=drift_step(s,dt)
        effective=(1.+dt*dt/36.,1.-dt*dt/36.,-dt/6.)
        norm=math.sqrt(sum(v*v for v in effective));x,y,z=(v/norm for v in effective)
        angle=dt*norm;c=math.cos(angle);si=math.sin(angle);t=1.-c
        expected=(x*x*t+c,x*y*t-z*si,x*z*t+y*si,
                  x*y*t+z*si,y*y*t+c,y*z*t-x*si,
                  x*z*t-y*si,y*z*t+x*si,z*z*t+c)
        for actual,want in zip(out.orientation,expected):self.assertAlmostEqual(actual,want,places=15)


if __name__=='__main__':unittest.main()
