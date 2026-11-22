from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_friction import pressure_factor,prepared_curve,mix_coefficients
from runtime_logspeed import log_speed_coordinate


class FrictionTests(unittest.TestCase):
    def pressure(self,x,**changes):
        args=dict(effective_load=x,material_50=.5,runtime_7c8=1,runtime_7cc=20,runtime_7d0=2,
                  coefficients=[(0,0,0,float(i)) for i in range(7)])
        args.update(changes);return pressure_factor(**args)

    def test_nearest_even_unsigned_branches(self):
        for x,expected in ((.5,0),(1.5,2),(2.5,2),(6.5,6),(-.5,0)):
            result=self.pressure(x);self.assertEqual(result.signed_bin,expected);self.assertEqual(result.factor,expected)
        for x in (-.6,6.500001,7.5):self.assertEqual(self.pressure(x).branch,'rational')
        self.assertEqual(self.pressure(8).factor,2)
        self.assertEqual(self.pressure(2**32).signed_bin,-0x80000000)

    def test_pressure_cubic_rounds_each_operation(self):
        result=self.pressure(2,coefficients=[(1,2,3,4)]*7)
        self.assertEqual(result.float32_stages,(2,4,8,11,22,26))
        self.assertEqual(result.factor,26)

    def test_curve_thresholds_and_logs_interface(self):
        curve=(5,0,2,3,4,10,7,8,9)
        self.assertEqual(prepared_curve(curve,0).branch,'low_constant')
        self.assertEqual(prepared_curve(curve,5).branch,'high_cubic')
        self.assertEqual(prepared_curve(curve,10).branch,'high_constant')
        self.assertEqual(prepared_curve(curve,2).value,(2*4+3)*(2*2)+2)
        log=log_speed_coordinate(1,0,contact_temperature=300,terrain_temperature=300,temperature_mix=0,
                                 reference_temperature=300,shift_numerator=0,shift_denominator=1)
        constant=lambda y:(0,0,y,0,0,0,y,0,0)
        result=mix_coefficients(log_coordinate=log,mixed_temperature=300,curve838=constant(2),curve898=constant(3),
                curve8f8=constant(4),curve958=constant(5),prepared_B=2,pressure=.5,local_1748=1,local_17f0=1,
                local_1640=1,local_15e0=1,terrain14=1,terrain18=1,terrain1c=1,surface_static=.5,surface_kinetic=.25)
        self.assertEqual(result['base'],2);self.assertEqual(result['mix'],10)
        self.assertEqual(result['mu_static'],7);self.assertEqual(result['mu_kinetic'],4.5)

    def test_nan_and_unsupported_rounding_policy(self):
        with self.assertRaises(ValueError):self.pressure(float('nan'))
        with self.assertRaises(NotImplementedError):self.pressure(1,rounding_mode='toward_zero')
        with self.assertRaises(ValueError):self.pressure(-2)
        with self.assertRaises(ValueError):prepared_curve((0,)*9,float('nan'))


if __name__=='__main__':unittest.main()
