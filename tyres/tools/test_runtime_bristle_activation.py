from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_bristle_activation import activate_bristle
from runtime_bristle_trial import sticking_trial


class ActivationTests(unittest.TestCase):
    def inputs(self):
        return dict(contact_point=(0,0,0),ring_center=(0,0,-1),tangent0=(1,0,0),normal=(0,0,1),tangent1=(0,1,0),
                    tangent_velocity=(2,0),normal_velocity=-1,penetration=.25,dt=1,spring=(4,4),damping=(1,1),
                    normal_load=20,static_coefficient=1,static_curve_value=2,material_1c0=3,material_1b8=4,
                    static_adhesion_scale=.5,static_relaxation=.4)

    def test_partial_step_activation(self):
        result=activate_bristle(**self.inputs())
        self.assertEqual(result.contact_fraction,.75);self.assertEqual(result.backward_time,-.25)
        self.assertEqual(result.anchor,(-.5,0,.25));self.assertAlmostEqual(result.history,1.5)
        self.assertEqual(result.trial_tangent_force,(-4,0));self.assertEqual(result.damping_power,1)
        self.assertEqual(result.next_state,1);self.assertFalse(result.clamped)

    def test_lower_time_bound_and_no_crossing(self):
        args=self.inputs();args['penetration']=2
        result=activate_bristle(**args);self.assertEqual(result.contact_fraction,0)
        self.assertEqual(result.backward_time,-1);self.assertEqual(result.history,0)
        args['penetration']=-1;result=activate_bristle(**args)
        self.assertEqual(result.anchor,(0,0,0));self.assertEqual(result.contact_fraction,1)
        self.assertEqual(result.damping_power,0)

    def test_clamp_retains_anchor_and_state_one(self):
        args=self.inputs();args.update(normal_load=1,static_relaxation=0)
        result=activate_bristle(**args)
        self.assertEqual(result.tangent_force,(-1,0));self.assertEqual(result.anchor,(-.5,0,.25))
        self.assertEqual(result.next_state,1)
        args['normal_load']=4;self.assertFalse(activate_bristle(**args).clamped)

    def test_following_stick_trial_accepts_activation_anchor(self):
        args=self.inputs();activation=activate_bristle(**args)
        keys=('contact_point','ring_center','tangent0','normal','tangent1','tangent_velocity','spring','damping','normal_load','static_coefficient')
        trial=sticking_trial(anchor=activation.anchor,effective_load=activation.effective_load,**{k:args[k] for k in keys})
        self.assertEqual(trial.tangent_trial_force,activation.trial_tangent_force)
        self.assertEqual(trial.branch,'stick')


if __name__=='__main__':unittest.main()
