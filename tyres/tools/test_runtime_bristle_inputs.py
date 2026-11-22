from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_bristle_inputs import initial_history,surface_factors,prepare_spring_damping,prepared_relaxation,dispatcher_material_inputs
from runtime_logspeed import log_speed_coordinate


class InputTests(unittest.TestCase):
    def history(self,code,**changes):
        values=dict(state_code=code,stored_history=2,static_curve=3,kinetic_curve=4,material_1c0=2,material_1b8=4,
                    material_1d0=2,material_1c8=2,static_adhesion_scale=1,kinetic_adhesion_scale=2,
                    static_relaxation=.5,kinetic_relaxation=.25,normal_load=20,normal_heat_input=6,auxiliary_normal=7,area_weight=.5)
        values.update(changes);return initial_history(**values)

    def test_state_history_and_normal_suppression(self):
        self.assertEqual(self.history(0).history,2.5);self.assertEqual(self.history(0).stored_history_for_transition,0)
        self.assertEqual(self.history(1).history,6);self.assertEqual(self.history(2).history,6.5)
        self.assertEqual(self.history(1).effective_load_after_area,7)
        result=self.history(1,normal_load=5)
        self.assertEqual((result.normal_load,result.normal_heat_input,result.auxiliary_normal),(0,0,0))
        self.assertFalse(result.increments_f88)
        self.assertTrue(self.history(1,normal_load=6).increments_f88)
        result=self.history(0,static_curve=1e200,material_1c0=1,material_1b8=0,
                            static_adhesion_scale=1e-200,static_relaxation=1e200,normal_load=1e201)
        self.assertEqual(result.history,5e199)  # Reassociation would overflow.

    def test_surface_interpolation_and_relaxation(self):
        self.assertEqual(surface_factors(((1,2,3),(3,4,5)),surface_index=0,local_17e0=.25),(1.5,2.5,3.5))
        self.assertEqual(surface_factors(((1,2,3),(3,4,5)),surface_index=1,local_17e0=.25),(3,4,5))
        self.assertEqual(prepared_relaxation(.5,3),1);self.assertEqual(prepared_relaxation(-.5,3),-1.5)

    def test_affine_spring_damper_producer(self):
        result=prepare_spring_damping(previous_f88=2,pressure=0,temperature=0,rotation_squared=0,
                affine_f90=(10,0,0,0),affine_fb0=(20,0,0,0),affine_fe0=(5,0,0,0),affine_1000=(10,0,0,0),
                runtime_fd0=2,runtime_fd8=3,material_1d8=2,material_1e0=1,material_1e8=2)
        self.assertAlmostEqual(result['1f8'],.6);self.assertAlmostEqual(result['208'],.3)
        self.assertEqual(result['210'],.2);self.assertEqual(result['218'],.125)
        self.assertEqual(result['reset_f88'],0)

    def test_pressure_mix_to_dispatcher_material(self):
        constant=(0,0,1,0,0,0,1,0,0)
        log=log_speed_coordinate(1,0,contact_temperature=300,terrain_temperature=300,temperature_mix=0,reference_temperature=300,shift_numerator=0,shift_denominator=1)
        result=dispatcher_material_inputs(history=self.history(1),log_speed=log,
            material={'50':1,'1f0':100,'200':200,'1f8':.01,'208':.005,'210':1,'218':2},
            pressure_runtime={'7c8':0,'7cc':1,'7d0':1},pressure_coefficients=((0,0,0,1),)*7,
            curves={key:constant for key in ('838','898','8f8','958')},
            mix_inputs={'prepared_B':1,'local_1748':1,'local_17f0':1,'local_1640':1,'local_15e0':1,'terrain14':1,'terrain18':1,'terrain1c':1},
            surface_table=((1,.5,2),),surface_index=0,local_17e0=0)
        self.assertEqual(result['effective_load'],7)
        self.assertEqual(result['common_material']['static_coefficient'],3)
        self.assertEqual(result['common_material']['kinetic_coefficient'],2)
        self.assertEqual(result['sliding_energy_multiplier'],2)


if __name__=='__main__':unittest.main()
