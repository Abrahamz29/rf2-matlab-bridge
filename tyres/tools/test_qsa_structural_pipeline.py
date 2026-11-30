import math,tempfile,unittest
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
from tyres.tools import test_qsa_axisymmetric_driver as fixtures
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline
from tyres.reconstruction.qsa_automated import AdaptiveHistory,AutomatedBlock
from tyres.reconstruction.qsa_convergence import completion_metric
from tyres.tools.run_qsa_structural import save_pipeline,restore_pipeline

class PipelineTests(unittest.TestCase):
    def fixture(self):
        state,inputs,contact=fixtures.DriverTests().fixture();state=replace(state,forces=((0.,0.,0.),)*16)
        calls=[]
        def prepare(model,settings,axisymmetric):
            calls.append((settings['selected_force'],settings['selected_torque'],axisymmetric))
            return SimpleNamespace(state=replace(state,ramp=settings['ramp'],damping=settings['damping']),
                assembly_inputs=dict(inputs),gas=None,plane_magnitudes=(0.,)*16)
        def block(current,**kw):
            symmetric=kw['axisymmetric'];metric=completion_metric(current.forces[:4] if symmetric else current.forces,
                total_mass=16.,full_state_count=16,section_count=4,axisymmetric=symmetric)
            return AutomatedBlock(current,kw['plane_magnitudes'],kw['adaptive_history'],(),metric)
        base={'gas':{},'ramp':1.,'damping':.99,'step_factor':.13,'time_scale_s':1e-6,'goal_load_n':0.}
        pipe=StructuralPipeline(SimpleNamespace(sha256='source'),base,total_mass=16.,condition=dict(gauge_pressure=150000.,temperature=298.15,rotation_squared=0.),
            adaptive_history=AdaptiveHistory(0,0.,0.,0.,0),display_counter=0,rounding_policy='nearest_even',prepare=prepare,block=block)
        def observe(case):
            center=[0.,0.,0.];rotation=[0.,0.,0.]
            if case==1:center[0]=640.
            if case==2:rotation[0]=200.
            if case==3:center[1]=640.
            if case==4:rotation[1]=200.
            return dict(test_index=case,ring=dict(center=center,rotation=rotation),completion={'complete':True})
        pipe.observe=observe
        return pipe,calls
    def test_five_fresh_initializations_and_completion_gates(self):
        p,calls=self.fixture()
        for stage in range(5):
            self.assertEqual(p.advance()['event'],'initialized_fresh_source');self.assertEqual(len(p.completed),stage)
            self.assertEqual(p.advance()['event'],'completed_test');self.assertEqual(len(p.completed),stage+1)
        self.assertTrue(p.done);self.assertEqual(len(calls),5);self.assertEqual([x[2] for x in calls],[True,True,True,False,False])
        self.assertEqual(p.reduction[-1]['reduction']['status'],'solved')
        with self.assertRaises(ValueError):p.advance()
    def test_checkpoint_resume_and_identity(self):
        original,_=self.fixture();original.advance();original.advance();original.advance()
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'checkpoint';save_pipeline(path,original,config_hash='cfg',helper_hash=None)
            resumed,_=self.fixture();restore_pipeline(path,resumed,config_hash='cfg',helper_hash=None)
            self.assertEqual(original.state,resumed.state);self.assertEqual(original.contact,resumed.contact)
            self.assertEqual(original.advance(),resumed.advance());self.assertEqual(original.completed,resumed.completed)
            with self.assertRaises(ValueError):restore_pipeline(path,resumed,config_hash='bad',helper_hash=None)
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'crt-checkpoint'
            save_pipeline(path,original,config_hash='cfg',helper_hash=None,
                          observer_source_sha256='source-hash',observer_backend_sha256='code-hash')
            resumed,_=self.fixture()
            restore_pipeline(path,resumed,config_hash='cfg',helper_hash=None,
                             observer_source_sha256='source-hash',observer_backend_sha256='code-hash')
            with self.assertRaisesRegex(ValueError,'observer_source_sha256'):
                restore_pipeline(path,resumed,config_hash='cfg',helper_hash=None)
            with self.assertRaisesRegex(ValueError,'observer_source_sha256'):
                restore_pipeline(path,resumed,config_hash='cfg',helper_hash=None,
                                 observer_source_sha256='other-source',observer_backend_sha256='code-hash')
            with self.assertRaisesRegex(ValueError,'observer_backend_sha256'):
                restore_pipeline(path,resumed,config_hash='cfg',helper_hash=None,
                                 observer_source_sha256='source-hash',observer_backend_sha256='other-code')

    def test_actual_observer_wiring_and_baseline_header_shape(self):
        p,_=self.fixture();p.advance()
        calls={'atan2':0,'sincos':0}
        def atan2(y,x):
            calls['atan2']+=1
            return math.atan2(y,x)
        def sin_cos(angle):
            calls['sincos']+=1
            return math.sin(angle),math.cos(angle)
        p.atan2_fn=atan2;p.sin_cos_fn=sin_cos
        p.model.nodes=[SimpleNamespace(fields=(SimpleNamespace(key='RingAndRim',values=(1.,10.)),)) for _ in range(2)]
        p.prepared.gas=SimpleNamespace(rim_volume=0.)
        p.last_completion=completion_metric(p.state.forces[:4],total_mass=16.,full_state_count=16,section_count=4,axisymmetric=True)
        result=StructuralPipeline.observe(p,0)
        self.assertEqual(len(result['header0_11']),12)
        self.assertEqual(result['header0_11'][9:],(0.,0.,0.))
        self.assertEqual(result['header0_11'][3],result['ring']['center'][0])
        self.assertEqual(result['header0_11'][4],result['ring']['rotation'][0])
        self.assertGreater(calls['atan2'],0)
        self.assertGreater(calls['sincos'],0)
        self.assertEqual(len(result['lookup_profile_f64']),8)
        self.assertEqual(result['lookup_profile_f64'][:2],p.state.positions[2][:2])
if __name__=='__main__':unittest.main()
