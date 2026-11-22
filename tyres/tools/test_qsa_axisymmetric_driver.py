import unittest
from tyres.tools import test_qsa_axisymmetric as fixtures
from tyres.reconstruction.qsa_step import StepState,GasSettings
from tyres.reconstruction.qsa_axisymmetric import axisymmetric_step
from tyres.reconstruction.qsa_axisymmetric_driver import run_axisymmetric

class DriverTests(unittest.TestCase):
    def fixture(self):
        kw=fixtures.AxisymmetricTests().fixture()
        p=kw.pop('positions');v=kw.pop('velocities');m=kw.pop('masses');groups=kw.pop('bulk_groups')
        forces=kw.pop('existing_forces');contact=kw.pop('existing_plane_magnitudes')
        offset=kw.pop('plane_offset');width=kw.pop('width_parameter');kw.pop('inner_pressure')
        return StepState(p,v,forces,m,groups,1.,0,1.,offset,(0.,0.),width),kw,contact

    def test_repeated_step_equivalence_and_contact_carry(self):
        state,inputs,contact=self.fixture();gas=GasSettings(True,0.,0.,0.,0.)
        kwargs=dict(assembly_inputs=inputs,gas=gas,step_factor=1.,time_scale=1e-6)
        first=axisymmetric_step(state,previous_plane_magnitudes=contact,**kwargs)
        second=axisymmetric_step(first.state,previous_plane_magnitudes=first.assembly.plane_magnitudes,**kwargs)
        run=run_axisymmetric(state,plane_magnitudes=contact,max_steps=2,stop_on_convergence=False,**kwargs)
        self.assertEqual(run.state,second.state);self.assertEqual(run.plane_magnitudes,second.assembly.plane_magnitudes)
        self.assertEqual(len(run.trace),3);self.assertEqual(run.stop_reason,'step_limit')
        metric=run.trace[0]['metric']
        self.assertEqual(metric['scaled_force_sum'],metric['active_force_sum']*4)
        self.assertEqual(metric['mean_force_norm'],metric['scaled_force_sum']/16)
        self.assertEqual(metric['threshold'],(16.+8.)*1e-5)
        self.assertEqual(run.trace[-1]['contact_load'],98.)

    def test_zero_budget_and_invalid_budget(self):
        s,i,c=self.fixture();kwargs=dict(assembly_inputs=i,gas=GasSettings(True,0.,0.,0.,0.),plane_magnitudes=c,step_factor=1.,time_scale=1e-6)
        r=run_axisymmetric(s,max_steps=0,**kwargs);self.assertIs(r.state,s);self.assertEqual(len(r.trace),1)
        with self.assertRaises(ValueError):run_axisymmetric(s,max_steps=-1,**kwargs)

    def test_validated_buffer_path_exact_and_checks_changed_state(self):
        from dataclasses import replace
        s,i,c=self.fixture();kw=dict(assembly_inputs=i,gas=GasSettings(True,0.,0.,0.,0.),plane_magnitudes=c,
            step_factor=1.,time_scale=1e-6,max_steps=4,stop_on_convergence=False)
        plain=run_axisymmetric(s,reuse_validated_buffers=False,**kw)
        fast=run_axisymmetric(s,reuse_validated_buffers=True,**kw)
        self.assertEqual(plain,fast)
        with self.assertRaises(ValueError):
            run_axisymmetric(replace(s,positions=((float('nan'),0.,0.),)+s.positions[1:]),**kw)

    def test_callback_dimension_mutation_rejected_after_first_step(self):
        s,i,c=self.fixture()
        def mutate(row):
            if row['iteration']==1:i['sections']=6
        with self.assertRaisesRegex(ValueError,'dimensions'):
            run_axisymmetric(s,assembly_inputs=i,gas=GasSettings(True,0.,0.,0.,0.),plane_magnitudes=c,
                step_factor=1.,time_scale=1e-6,max_steps=3,stop_on_convergence=False,on_trace=mutate)

if __name__=='__main__':unittest.main()
