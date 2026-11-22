import math
import unittest
from tyres.reconstruction.gas_state import initialize_gas
from tyres.reconstruction.runtime_gas_pressure import PreparedGasCp,native_pressure_power,update_gas_pressure


class GasPressureTests(unittest.TestCase):
    def fixture(self):
        state=initialize_gas(.025,200000.,348.15)
        calls=[]
        def volume(p,t,r):
            calls.append((p,t,r))
            return (.025,0.,0.,0.)
        args=dict(thermal_enabled=True,cp=PreparedGasCp(((300.,0.),),(720.,),(1.,0.,1.,1.)),
                  gas_factor_1268=1.,carcass_temperature=350.,rotation_squared=5000.,
                  contact_normal_load=4000.,volume_coefficients=volume)
        return state,args,calls

    def test_equilibrium_four_steps_nine_lookups_no_crt(self):
        state,args,calls=self.fixture()
        def forbidden(*args):raise AssertionError('Unexpected CRT power')
        result=update_gas_pressure(state,**args,crt_pow=forbidden)
        self.assertEqual(len(result.iterations),4)
        self.assertEqual(len(calls),9)
        self.assertEqual(result.state,state)
        self.assertTrue(all(row['residual']==0. for row in result.iterations))
        self.assertTrue(all(row['power_branches']==('near_unity_polynomial',)*3 for row in result.iterations))

    def test_constant_volume_compression_matches_adiabatic_relation(self):
        state,args,calls=self.fixture()
        target=state.volume_m3*.9999
        args['volume_coefficients']=lambda *x:(target,0.,0.,0.)
        result=update_gas_pressure(state,**args)
        gamma=(720.+8.31447215)/720.
        ratio=state.volume_m3/target
        self.assertAlmostEqual(result.state.absolute_pressure_pa,state.absolute_pressure_pa*ratio**gamma,places=7)
        self.assertAlmostEqual(result.state.temperature_k,state.temperature_k*ratio**(gamma-1.),places=10)
        self.assertEqual(result.state.volume_m3,target)

    def test_cp_uses_stored_inverse_and_boundaries(self):
        cp=PreparedGasCp(((100.,.02),(200.,0.)),(10.,20.),(.5,-.2,.5,1.2))
        self.assertEqual(cp.evaluate(125.),15.)
        self.assertEqual(cp.evaluate(0.),8.)
        self.assertEqual(cp.evaluate(250.),22.)
        with self.assertRaises(ValueError):PreparedGasCp(((200.,1.),(100.,0.)),(1.,2.),(1.,0.,1.,1.))

    def test_power_strict_exponent_boundary_and_signed_fallback(self):
        calls=[]
        def fake(b,e):calls.append((b,e));return 12.
        self.assertEqual(native_pressure_power(1.,9.999,crt_pow=fake),(1.,'near_unity_polynomial'))
        self.assertEqual(native_pressure_power(1.,10.,crt_pow=fake),(12.,'nonnegative_crt'))
        self.assertEqual(native_pressure_power(-2.,3.,crt_pow=fake),(-12.,'negative_signed_crt'))
        self.assertEqual(calls,[(1.,10.),(2.,3.)])
        actual,branch=native_pressure_power(1.0001,1.3)
        self.assertEqual(branch,'near_unity_polynomial')
        self.assertAlmostEqual(actual,math.pow(1.0001,1.3),places=14)

    def test_disabled_preserves_state_without_lookup(self):
        state,args,calls=self.fixture();args['thermal_enabled']=False
        result=update_gas_pressure(state,**args)
        self.assertIs(result.state,state);self.assertEqual(calls,[])

    def test_invalid_volume_rejected(self):
        state,args,calls=self.fixture();args['volume_coefficients']=lambda *x:(-1.,0.,0.,0.)
        with self.assertRaisesRegex(ValueError,'lookup volume'):update_gas_pressure(state,**args)


if __name__=='__main__':unittest.main()
