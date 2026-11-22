from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_heat_wear import DepthState,transfer_depth_heat,remove_depth_material


class HeatWearTests(unittest.TestCase):
    def test_transfer_energy_with_consistent_explicit_capacities(self):
        capacities=(1,2,4,8,16);t=(300,310,320,330,340)
        state=DepthState(t,.1,10,(1/2,1/2,1/4,1/4))
        result=transfer_depth_heat(state,.1,material_178=1,material_1a0=1/8,material_1a8=1/8,material_1b0=1/16)
        self.assertEqual(result.scaled_differences,(1,1,1,1))
        self.assertAlmostEqual(sum(c*v for c,v in zip(capacities,t)),sum(c*v for c,v in zip(capacities,result.state.temperatures)))
        self.assertEqual(result.state.temperatures,(301,310,320,330,339.9375))

    def wear(self,state,amount):
        return remove_depth_material(state,amount,material_80=2,material_88=.02,material_90=3,
                                     material_180=1,material_188=.1,material_190=.2,material_198=2)

    def test_wear_uses_old_temperatures_and_old_reciprocal(self):
        state=DepthState((300,310,320,330,340),.1,10,(1,2,3,4))
        result=self.wear(state,.03)
        self.assertEqual(result.used_removal,.02)
        self.assertEqual(result.temperature_mix_fraction,.2)
        self.assertEqual(result.state.temperatures,(300,310,318,329.6,339.4))
        self.assertEqual(result.state.thickness_30,.08)
        self.assertEqual(result.state.coefficients_40_58,(12.5,15.625,23.4375,23.4375))

    def test_zero_thickness_and_negative_removal_native_behavior(self):
        state=DepthState((300,)*5,.01,100,(0,)*4)
        result=self.wear(state,1)
        self.assertEqual(result.state.thickness_30,0)
        self.assertEqual(result.state.coefficients_40_58,(23.4375,)*4)
        result=self.wear(state,-.01)
        self.assertEqual(result.used_removal,-.01)
        self.assertEqual(result.state.thickness_30,.02)

    def test_nonfinite_rejected(self):
        with self.assertRaises(ValueError):self.wear(DepthState((300,)*5,.1,10,(0,)*4),float('nan'))


if __name__=='__main__':unittest.main()
