import unittest
from tyres.reconstruction.qsa_calibration import calibrate


class CalibrationTests(unittest.TestCase):
    def controls(self):
        return dict(axisymmetric=True,damping=.99,fixed_pressure=False,pressure_pa=251325.,
                    carcass_temperature_k=298.15,angular_speed_rad_s=0.,plane_normal=(1.,0.,0.),
                    plane_offset=-2.,ramp=.2,time_scale_s=7e-7,step_factor=.13,auto_damping=True)

    def test_native_trial_order_history_and_restoration(self):
        original=self.controls(); preparations=[]; recomputes=[]; steps=[]
        def prepare(c):
            preparations.append(c.copy())
            return {'force':0.,'counter':0xffffffff}
        def evaluate(s,c,*,recalculate):
            recomputes.append(recalculate)
            if recalculate:s=dict(s,force=10.)
            return s,10. if recalculate else (9. if c['time_scale_s']<6e-6 else 10.)
        def advance(s,c):
            steps.append((s['force'],c.copy()))
            c.update(ramp=c['ramp']+.0002,damping=c['damping']-.001)
            return dict(force=20.,counter=(s['counter']+1)&0xffffffff),c
        result=calibrate(original,[(0.,-.3),(1.,.2)],prepare=prepare,evaluate=evaluate,advance=advance)
        self.assertEqual(len(result.trials),13)
        self.assertEqual(len(preparations),14)
        self.assertEqual(recomputes,[True]+[False]*13)
        self.assertEqual([f for f,c in steps[::2]],[10.]+[0.]*12)
        self.assertEqual([f for f,c in steps[1::2]],[20.]*13)
        self.assertEqual(preparations[0]['plane_offset'],-.3*.95)
        self.assertEqual(preparations[0]['pressure_pa'],600.)
        self.assertEqual(preparations[0]['carcass_temperature_k'],250.)
        self.assertEqual(preparations[0]['angular_speed_rad_s'],400.)
        self.assertEqual(preparations[0]['step_factor'],.13)
        self.assertEqual(preparations[0]['damping'],.9)
        self.assertAlmostEqual(preparations[1]['damping'],.898)
        self.assertAlmostEqual(result.controls['ramp'],.2052)
        self.assertEqual(result.controls['damping'],original['damping'])
        self.assertEqual(result.controls['plane_normal'],original['plane_normal'])
        self.assertEqual(result.state['force'],0.)
        self.assertEqual(original,self.controls())
        self.assertLess(result.timestep,6e-6*.96)
        self.assertLess(6e-6*.96-result.timestep,(1e-5-1e-11)/8192*.96)

    def test_equal_residual_rejects_and_nonfinite_is_not_success(self):
        def advance(s,c):return s,c
        result=calibrate(self.controls(),[(0.,1.)],prepare=lambda c:None,
                         evaluate=lambda s,c,**k:(s,1.),advance=advance)
        self.assertTrue(all(not t.accepted for t in result.trials))
        self.assertEqual(result.timestep,1e-11*.96)
        with self.assertRaises(ValueError):
            calibrate(self.controls(),[(0.,1.)],prepare=lambda c:None,
                      evaluate=lambda s,c,**k:(s,float('nan')),advance=advance)


if __name__=='__main__':unittest.main()
