from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_heat_wear import DepthState
from runtime_thermal_contact import pre_bristle_thermal,post_bristle_thermal


class CallerTests(unittest.TestCase):
    def state(self):return DepthState((300,310,320,330,340),.1,10,(1,1,1,1))

    def test_half_step_exchange_uses_saved_temperature(self):
        material={key:1. for key in ('110','118','178','1a0','1a8','1b0','158','150')}
        result=pre_bristle_thermal(self.state(),thermal_enabled=True,dt=1,remaining_time_28=2,normal_power_force=0,
                local_1898=3,effective_load_before_area=2,temperature_1780=400,local_1650=0,local_17e0=0,
                material=material,runtime={'7e0':0,'7e8':0,'7f0':0})
        self.assertEqual(result.exchange_old_t4,340)
        self.assertEqual(result.stages[1][1][4],335)
        self.assertEqual(result.state.temperatures[4],395)
        self.assertEqual(result.remaining_time_28,1.5)

    def test_thermal_off_retains_state_but_reports_normal_power(self):
        state=self.state()
        result=pre_bristle_thermal(state,thermal_enabled=False,dt=1,remaining_time_28=2,normal_power_force=4,
                local_1898=3,effective_load_before_area=2,temperature_1780=400,local_1650=0,local_17e0=0,
                material={},runtime={})
        self.assertIs(result.state,state);self.assertEqual(result.normal_power_increment_13d8,12)
        self.assertEqual(result.remaining_time_28,2)

    def post(self,heat,wear,power=1):
        material={'50':.01,'68':.1,'70':10,'80':1,'88':.05,'90':1,'180':1,'188':1,'190':1,'198':1,'100':2,'110':3,'118':4}
        return post_bristle_thermal(self.state(),thermal_enabled=heat,wear_enabled=wear,dt=.1,sliding_power_unscaled=power,
                sliding_energy_multiplier=2,damping_power=5,log_coordinate=-.5,abrasion_origin_a48=0,abrasion_scale_a50=1,
                abrasion_table=(1,)*32,wear_grip_table=tuple(i/31 for i in range(32)),material=material)

    def test_wear_independent_of_heat_and_diagnostic_independent_of_wear(self):
        for heat in (False,True):
            for wear in (False,True):
                result=self.post(heat,wear)
                self.assertEqual(result.abrasion_rate_increment_13f0,.02)
                self.assertEqual(result.requested_removal,.002)
                self.assertEqual(result.used_removal,.002 if wear else 0)
                self.assertEqual(result.table_index,0);self.assertEqual(result.table_fraction,-.5)
                expected=(['wear'] if wear else [])+(['friction_heat','damping_heat'] if heat else [])
                self.assertEqual([label for label,_ in result.stages],expected)

    def test_no_slide_still_adds_damping_heat(self):
        result=self.post(True,True,0)
        self.assertEqual(result.state.temperatures,(301.5,310,320,332,340))
        self.assertEqual(result.used_removal,0)
        self.assertEqual([s[0] for s in result.stages],['damping_heat'])


if __name__=='__main__':unittest.main()
