import unittest
from tyres.reconstruction.qsa_automated import AdaptiveHistory,adaptive_update,structural_settings

class AutomatedTests(unittest.TestCase):
    def test_actual_axisymmetric_block_cached_and_uncached_exact(self):
        from tyres.tools import test_qsa_axisymmetric_driver as fixtures
        from tyres.reconstruction.qsa_step import GasSettings
        from tyres.reconstruction.qsa_automated import run_structural_block
        state,inputs,contact=fixtures.DriverTests().fixture()
        kw=dict(assembly_inputs=inputs,gas=GasSettings(True,0.,0.,0.,0.),axisymmetric=True,
            plane_magnitudes=contact,adaptive_history=AdaptiveHistory(0,0.,0.,0.,0),
            round_to_int=round,step_factor=.13,time_scale=1e-6)
        plain=run_structural_block(state,reuse_validated_buffers=False,reuse_bulk_topology=False,**kw)
        fast=run_structural_block(state,reuse_validated_buffers=True,**kw)
        self.assertEqual(plain,fast)
    def test_call_batch_does_not_stop_at_early_convergence(self):
        from dataclasses import replace
        from types import SimpleNamespace
        from unittest.mock import patch
        from tyres.tools import test_qsa_axisymmetric_driver as fixtures
        from tyres.reconstruction.qsa_step import GasSettings
        from tyres.reconstruction.qsa_automated import run_structural_block
        state,inputs,contact=fixtures.DriverTests().fixture()
        state=replace(state,forces=((0.,0.,0.),)*len(state.positions))
        fake=SimpleNamespace(state=state,assembly=SimpleNamespace(plane_magnitudes=contact))
        for symmetric,expected,name in ((True,1000,'axisymmetric_step'),(False,100,'nonaxisymmetric_step')):
            with patch('tyres.reconstruction.qsa_automated.'+name,return_value=fake) as step:
                result=run_structural_block(state,assembly_inputs=inputs,gas=GasSettings(True,0.,0.,0.,0.),
                    axisymmetric=symmetric,plane_magnitudes=contact,adaptive_history=AdaptiveHistory(0,0.,0.,0.,0),
                    round_to_int=round,step_factor=.13,time_scale=1e-6)
                self.assertEqual(step.call_count,expected);self.assertEqual(len(result.observations),expected)
                self.assertEqual(sum(o.sampled for o in result.observations),expected//4)
                self.assertTrue(result.completion.complete)
    def test_sample_cadence_and_divergence(self):
        h=AdaptiveHistory(2,1100.,1001.,1200.,0)
        a=adaptive_update(h,mean_force=1300.,ramp=1.,user_dt_multiplier=.13,round_to_int=round)
        self.assertFalse(a.sampled);self.assertEqual(a.ramp,1.)
        b=adaptive_update(a.history,mean_force=1300.,ramp=1.,user_dt_multiplier=.13,round_to_int=round)
        self.assertTrue(b.sampled);self.assertTrue(b.divergence_reset);self.assertEqual(b.ramp,.5)
        self.assertEqual(b.history.previous_previous_mean,1100.)
    def test_stagnation_cap_boundary_and_round_policy(self):
        h=AdaptiveHistory(3,1.,1.,1.,24)
        a=adaptive_update(h,mean_force=1.,ramp=1.,user_dt_multiplier=1.,round_to_int=round)
        self.assertEqual(a.stagnation_limit,25);self.assertEqual(a.ramp,.75)
        for value in (.995,1.005):
            a=adaptive_update(h,mean_force=value,ramp=1.,user_dt_multiplier=1.,round_to_int=round)
            self.assertEqual(a.history.stagnant_samples,0);self.assertFalse(a.stagnation_cap)
        a=adaptive_update(h,mean_force=1.,ramp=.4,user_dt_multiplier=1.,round_to_int=round)
        self.assertEqual(a.ramp,.4)
    def test_structural_loads_and_preserved_controls(self):
        base={'gas':{'temperature_k':299.,'moles':3.,'rim_volume':.1},'ramp':.67,'damping':.91,'step_factor':.13,'goal_load_n':0.}
        expected=[([0.,0.,0.],[0.,0.,0.]),([80.,0.,0.],[0.,0.,0.]),([0.,0.,0.],[25.,0.,0.]),([0.,80.,0.],[0.,0.,0.]),([0.,0.,0.],[0.,25.,0.])]
        for index,(force,torque) in enumerate(expected):
            s,axisym=structural_settings(base,test_index=index,total_mass=2.,gauge_pressure=150000.,temperature=298.15,rotation_squared=4.)
            self.assertEqual(axisym,index<3);self.assertEqual(s['selected_force'],force);self.assertEqual(s['selected_torque'],torque)
            self.assertEqual(s['ramp'],.67);self.assertEqual(s['damping'],.91);self.assertEqual(s['gas']['temperature_k'],299.)
            self.assertEqual(s['gas']['pressure_pa'],251325.);self.assertEqual(s['plane_offset'],-2.)
            self.assertEqual(s['width_parameter'],-1.)
if __name__=='__main__':unittest.main()
