import json,random,struct,tempfile,shutil,unittest
from dataclasses import replace,fields,is_dataclass
from pathlib import Path
from unittest.mock import patch
from tyres.reconstruction.native_qsa_stages import NativeQsaStages
from tyres.reconstruction.qsa_step import GasSettings,nonaxisymmetric_step
from tyres.tools import test_qsa_step as fixtures
DLL=Path(__file__).resolve().parents[1]/'output/reconstruction/native/rf2_qsa_stages.dll'
def float_bits(value):
    if type(value) is float:return [struct.pack('d',value)]
    if is_dataclass(value):return [x for field in fields(value) for x in float_bits(getattr(value,field.name))]
    if isinstance(value,dict):return [x for v in value.values() for x in float_bits(v)]
    if isinstance(value,(tuple,list)):return [x for v in value for x in float_bits(v)]
    return []

@unittest.skipUnless(DLL.exists(),'Optional local QSA stage DLL not built')
class NativeStagesTests(unittest.TestCase):
    def test_random_complete_steps_and_stage_snapshots_bit_exact(self):
        kernel=NativeQsaStages(DLL);rng=random.Random(125421)
        for iteration in range(64):
            state,inputs=fixtures.StepTests().fixture()
            state=replace(state,positions=tuple(tuple(x*(.95,.9999,1.,1.0001,1.05)[iteration%5]+rng.uniform(-.00001,.00001) for x in row) for row in state.positions),
                velocities=tuple(tuple(rng.uniform(-.01,.01) for x in row) for row in state.velocities),
                forces=tuple(tuple(rng.uniform(-10.,10.) for x in row) for row in state.forces),step_counter=31 if iteration%8==0 else 3)
            for row in inputs['link_coefficients']:
                for c in row:
                    if c is not None:c.update(tension_stiffness=rng.uniform(1e4,1e6),compression_stiffness=rng.uniform(1e4,1e6),tension_fraction=.0003,compression_fraction=-.0018,blend=.8571428571428571,bypass_transition=iteration%3==0,damping=3.)
            kw=dict(gas=GasSettings(True,rng.uniform(-100.,100.),0.,0.,0.),step_factor=.13,time_scale=1e-6,auto_damping=True)
            expected=nonaxisymmetric_step(state,assembly_inputs=inputs,**kw)
            actual=nonaxisymmetric_step(state,assembly_inputs={**inputs,'stage_kernel':kernel},**kw)
            self.assertEqual(expected,actual);self.assertEqual(float_bits(expected),float_bits(actual))
    def test_invalid_input_and_mutated_coefficients_rejected(self):
        k=NativeQsaStages(DLL);s,i=fixtures.StepTests().fixture();kw=dict(count=2,layers=2,sections=4)
        with self.assertRaises(ValueError):k.pressure(s.positions[:-1],s.forces,inner_pressure=1.,outer_pressure=0.,**kw)
        with self.assertRaises(ValueError):k.pressure(s.positions,s.forces,inner_pressure=float('nan'),outer_pressure=0.,**kw)
        i['link_coefficients'][0][0]['damping']=-1.
        with self.assertRaises(ValueError):k.links(s.positions,s.velocities,s.forces,i['link_coefficients'],**kw)
        i['link_coefficients'][0][0]['damping']=0.
        with self.assertRaises(ValueError):k.links(((0.,0.,0.),)*len(s.positions),s.velocities,s.forces,i['link_coefficients'],**kw)
    def test_pipeline_routes_optional_backend_only_to_full_cases_and_resume(self):
        from tyres.tools import test_qsa_structural_pipeline as pipeline_tests
        from tyres.tools.run_qsa_structural import save_pipeline,restore_pipeline
        kernel=NativeQsaStages(DLL);pipe,_=pipeline_tests.PipelineTests().fixture();pipe.stage_kernel=kernel
        for case in range(3):
            pipe.advance();self.assertNotIn('stage_kernel',pipe.prepared.assembly_inputs);pipe.advance()
        pipe.advance();self.assertIs(pipe.prepared.assembly_inputs['stage_kernel'],kernel)
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'checkpoint';save_pipeline(target,pipe,config_hash='cfg',helper_hash=None)
            metadata=json.loads((target/'metadata.json').read_text());self.assertEqual(metadata['stage_kernel_sha256'],kernel.build_report['output_sha256'])
            resumed,_=pipeline_tests.PipelineTests().fixture();resumed.stage_kernel=kernel
            restore_pipeline(target,resumed,config_hash='cfg',helper_hash=None)
            self.assertIs(resumed.prepared.assembly_inputs['stage_kernel'],kernel)
            self.assertEqual(resumed.state,pipe.state)

    def test_source_hash_mismatch_rejected_before_load(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'stage.dll';shutil.copyfile(DLL,p);d=json.loads(DLL.with_suffix('.build.json').read_text());d['source_sha256']='0'*64;p.with_suffix('.build.json').write_text(json.dumps(d))
            with patch('tyres.reconstruction.native_qsa_stages.ctypes.CDLL') as loader:
                with self.assertRaisesRegex(ValueError,'source'):NativeQsaStages(p)
                loader.assert_not_called()
if __name__=='__main__':unittest.main()
