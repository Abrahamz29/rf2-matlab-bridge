from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_bristle_trial import sticking_trial


class BristleTrialTests(unittest.TestCase):
    def inputs(self):
        return dict(anchor=(.2,.3,0),contact_point=(0,0,0),ring_center=(0,0,-1),
                    tangent0=(1,0,0),normal=(0,0,1),tangent1=(0,1,0),
                    tangent_velocity=(.5,-.5),spring=(100,200),damping=(2,4),effective_load=100,
                    normal_load=80,static_coefficient=1)

    def test_analytic_trial_and_anchor_torque(self):
        result=sticking_trial(**self.inputs())
        self.assertEqual(result.branch,'stick')
        self.assertEqual(result.tangent_trial_force,(19,62))
        self.assertEqual(result.damping_power,1.5)
        self.assertEqual(result.world_force,(19,62,80))
        self.assertEqual(result.world_torque,(-38,3,.2*62-19*.3))
        self.assertEqual(result.threshold_residual,5795)

    def test_equality_and_overload_slide_without_fake_force(self):
        inputs=self.inputs();inputs.update(anchor=(1,0,0),tangent_velocity=(0,0),spring=(100,100))
        for load in (100,99):
            inputs['effective_load']=load;result=sticking_trial(**inputs)
            self.assertEqual(result.branch,'slide_transition');self.assertEqual(result.transition_to_state,2)
            self.assertIsNone(result.world_force);self.assertIsNone(result.world_torque)
        inputs['effective_load']=101;self.assertEqual(sticking_trial(**inputs).branch,'stick')

    def test_nonpositive_load_does_not_invent_contact_state(self):
        inputs=self.inputs()
        for load in (0,-1):
            inputs['effective_load']=load;result=sticking_trial(**inputs)
            self.assertEqual(result.branch,'nonpositive_effective_load')
            self.assertIsNone(result.transition_to_state);self.assertIsNone(result.damping_power)


if __name__=='__main__':unittest.main()
