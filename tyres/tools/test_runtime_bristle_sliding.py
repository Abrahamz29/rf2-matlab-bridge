from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_bristle_sliding import sliding_continuation,transition_load


class SlidingTests(unittest.TestCase):
    def inputs(self):
        # Explicit deterministic test double. This is NOT a hardware accuracy test.
        return dict(entry_state=2,contact_point=(0,0,0),ring_center=(0,0,-1),tangent0=(1,0,0),normal=(0,0,1),tangent1=(0,1,0),
                    tangent_velocity=(1,0),history_velocity=(1,0),inverse_spring=(.01,.01),spring=(100,100),damping=(2,2),
                    effective_load=10,normal_load=20,kinetic_coefficient=.5,static_coefficient=1,rsqrtss=lambda x:1.)

    def test_continuing_slide_power_and_anchor(self):
        result=sliding_continuation(**self.inputs())
        self.assertEqual(result.tangent_force,(-5,0));self.assertEqual(result.sliding_power_unscaled,5)
        self.assertEqual(result.anchor,(-.05,0,0));self.assertEqual(result.world_force,(-5,0,20))
        self.assertEqual(result.next_state,2)

    def test_reversal_strict_clamp_and_history(self):
        inputs=self.inputs();inputs.update(history_velocity=(-1,0),restick_effective_load=7)
        result=sliding_continuation(**inputs)
        self.assertEqual(result.next_state,1);self.assertFalse(result.restick_clamped)
        self.assertEqual(result.tangent_force,(-7,0));self.assertEqual(result.anchor,(-.05,0,0))
        self.assertEqual(result.history_velocity,(-1,0));self.assertEqual(result.sliding_power_unscaled,0)
        inputs['restick_effective_load']=3;result=sliding_continuation(**inputs)
        self.assertTrue(result.restick_clamped);self.assertEqual(result.tangent_force,(-3,0));self.assertEqual(result.anchor,(-.03,0,0))

    def test_new_slide_and_required_native_primitive(self):
        inputs=self.inputs();inputs['entry_state']=1
        result=sliding_continuation(**inputs);self.assertEqual(result.sliding_power_unscaled,0)
        inputs['rsqrtss']=lambda x:1.000000000000001
        with self.assertRaises(ValueError):sliding_continuation(**inputs)

    def test_prepared_history_blending(self):
        result=transition_load(current_history=2,stored_history=6,material_input=3,material_slope=2,material_intercept=4,
                               adhesion_scale=.5,relaxation=.4,normal_load=10)
        self.assertEqual(result.target,5);self.assertEqual(result.halfway_history,4)
        self.assertEqual(result.updated_history,4.2);self.assertEqual(result.effective_load,5.8)


if __name__=='__main__':unittest.main()
