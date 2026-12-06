"""Direct ordering/sign checks for the bounded source hub controller."""
from dataclasses import replace
import math
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tyres.reconstruction.runtime_ring_coupling import CoupledBody
from tyres.reconstruction.runtime_ttool_hub_controller import (
    initial_hub_state,advance_hub_controller,coupled_hub_input,FIXED_DT,HUB_INVERSE_MASS)

class ControllerTests(unittest.TestCase):
    def initial(self,velocity=(0.,0.,-20.),omega=(0.,0.,0.),orientation=(1.,0.,0.,0.,1.,0.,0.,0.,1.)):
        return initial_hub_state(CoupledBody((0.,.28,0.),velocity,orientation,omega,(0.,0.,0.),(0.,0.,0.)),rotation_counter=61)
    def test_goal_difference_kick_then_drift(self):
        initial=self.initial()
        for measured in (0.,2000.,4000.):
            result=advance_hub_controller(initial,reaction_force=(123.,measured,456.),reaction_torque=(10.,20.,30.),goal_load_n=2000.)
            force=measured-2000.;expected_v=(FIXED_DT*HUB_INVERSE_MASS)*force
            self.assertEqual(result.applied_force,(0.,force+0.,0.))
            self.assertEqual(result.state.velocity,(0.,expected_v,-20.))
            self.assertEqual(result.state.position[1],FIXED_DT*expected_v+.28)
            self.assertEqual(result.applied_torque,(0.,0.,0.))
    def test_nonpositive_target_does_not_cancel_existing_velocity(self):
        for goal in (-1.,0.):
            initial=self.initial(velocity=(2.,-.3,-20.))
            result=advance_hub_controller(initial,reaction_force=(1.,9000.,2.),reaction_torque=(2.,3.,4.),goal_load_n=goal)
            self.assertFalse(result.target_load_active)
            self.assertEqual(result.state.velocity,initial.velocity)
            self.assertEqual(result.state.position[1],FIXED_DT*(-.3)+.28)
            next_input=coupled_hub_input(result.state)
            self.assertEqual(next_input.force,(0.,0.,0.));self.assertEqual(next_input.torque,(0.,0.,0.))
    def test_free_rolling_uses_axle_torque_without_zero_slip_constraint(self):
        initial=self.initial(omega=(-60.,0.,0.))
        result=advance_hub_controller(initial,reaction_force=(0.,0.,0.),reaction_torque=(45.,1e4,-1e4),free_rolling=True)
        self.assertEqual(result.applied_torque,(45.,0.,0.))
        self.assertAlmostEqual(result.state.angular_velocity[0],-60.+FIXED_DT*45./.45,places=12)
        self.assertEqual(result.state.velocity[2],-20.)
        self.assertNotEqual(result.state.angular_velocity[0],-20./.325)
    def test_projection_order_and_camber_axis(self):
        orientation=(.36,.8,.48,.48,-.6,.64,.8,0.,-.6)
        initial=self.initial(orientation=orientation)
        torque=(1e16/.36,-1e16/.48,1./.8)
        result=advance_hub_controller(initial,reaction_force=(0.,0.,0.),reaction_torque=torque,free_rolling=True)
        self.assertEqual(result.axle_torque,1.)
        self.assertEqual(result.applied_torque,(.36,.48,.8))
    def test_invalid_inputs(self):
        base=dict(reaction_force=(0.,1.,0.),reaction_torque=(0.,0.,0.))
        for values in (dict(goal_load_n=float('nan')),dict(goal_load_n=20001.),dict(goal_load_n=-2.),
                       dict(dt=.001),dict(free_rolling=1),dict(rigid_ring_enabled=False),
                       dict(reaction_force=(0.,float('inf'),0.))):
            with self.assertRaises(ValueError): advance_hub_controller(self.initial(),**dict(base,**values))
        with self.assertRaises(ValueError): advance_hub_controller(replace(self.initial(),inverse_mass=1.),**base)

if __name__=='__main__': unittest.main()
