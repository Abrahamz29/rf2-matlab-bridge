import math
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_rigid_ring import RigidRingState
from runtime_ring_frame import ring_frame_step


class RingFrameTests(unittest.TestCase):
    def state(self):
        return RigidRingState((0.,0.,0.),(0.,0.,0.),(1.,0.,0.,0.,1.,0.,0.,0.,1.),
                              (0.,0.,0.),(0.,0.,0.),.5,(2.,2.,2.),(.5,.5,.5),(.5,0.,.5,0.,0.,.5),100)

    def run_frame(self,**changes):
        args=dict(state=self.state(),dt=.01,force=(0.,0.,0.),torque=(0.,0.,0.),enabled=True,
                  mass=2.,sector_first_moments=((0.,0.,0.),)*8,external_acceleration=(0.,0.,0.))
        args.update(changes);return ring_frame_step(**args)

    def test_disabled_is_literal_noop(self):
        s=self.state();r=self.run_frame(state=s,enabled=False,dt=float('nan'),mass=float('nan'))
        self.assertIs(r.state,s);self.assertIsNone(r.local_mass_offset)

    def test_external_acceleration_semimplicit(self):
        r=self.run_frame(external_acceleration=(0.,-10.,0.))
        self.assertEqual(r.force,(0.,-20.,0.));self.assertEqual(r.state.velocity,(0.,-.1,0.))
        self.assertEqual(r.state.position,(0.,-.001,0.))

    def test_offset_torque_before_external_force(self):
        sectors=((2.,0.,0.),)+((0.,0.,0.),)*7
        r=self.run_frame(dt=0.,force=(0.,3.,0.),sector_first_moments=sectors,external_acceleration=(0.,10.,0.))
        self.assertEqual(r.local_mass_offset,(-1.,0.,0.))
        self.assertEqual(r.torque,(0.,0.,3.));self.assertEqual(r.force,(0.,23.,0.))

    def test_frame_preserves_world_mass_center(self):
        sectors=((2.,0.,0.),)+((0.,0.,0.),)*7
        r=self.run_frame(torque=(0.,0.,200.),sector_first_moments=sectors)
        for p,new,old in zip(r.state.position,r.new_world_offset,r.old_world_offset):
            self.assertAlmostEqual(p+new,old,places=15)
        self.assertNotEqual(r.old_world_offset,r.new_world_offset)

    def test_bad_sector_shape(self):
        with self.assertRaises(ValueError):self.run_frame(sector_first_moments=((0.,0.,0.),)*7)


if __name__=='__main__':unittest.main()
