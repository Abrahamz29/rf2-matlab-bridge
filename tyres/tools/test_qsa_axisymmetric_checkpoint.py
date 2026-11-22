import gzip,json,tempfile,unittest
from pathlib import Path
from tyres.tools import test_qsa_axisymmetric_driver as fixtures
from tyres.reconstruction.qsa_axisymmetric_driver import run_axisymmetric
from tyres.reconstruction.qsa_step import GasSettings
from tyres.tools.qsa_axisymmetric_checkpoint import save_axisymmetric_checkpoint,load_axisymmetric_checkpoint

class CheckpointTests(unittest.TestCase):
    def test_split_run_exact_and_identity_guards(self):
        state,inputs,contact=fixtures.DriverTests().fixture()
        kw=dict(assembly_inputs=inputs,gas=GasSettings(True,0.,0.,0.,0.),step_factor=1.,time_scale=1e-6,stop_on_convergence=False)
        checkpoints=[]
        whole=run_axisymmetric(state,plane_magnitudes=contact,max_steps=4,checkpoint_every=2,
            on_checkpoint=lambda iteration,current,plane:checkpoints.append((iteration,current,plane)),**kw)
        self.assertEqual([x[0] for x in checkpoints],[2,4])
        self.assertEqual(checkpoints[-1][1],whole.state)
        self.assertEqual(checkpoints[-1][2],whole.plane_magnitudes)
        first=run_axisymmetric(state,plane_magnitudes=contact,max_steps=2,**kw)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'checkpoint.gz'
            ids=dict(source_sha256='source',settings_sha256='settings')
            save_axisymmetric_checkpoint(path,first.state,first.plane_magnitudes,iteration=2,**ids)
            restored,plane,iteration=load_axisymmetric_checkpoint(path,state,**ids)
            self.assertEqual(iteration,2)
            second=run_axisymmetric(restored,plane_magnitudes=plane,max_steps=2,**kw)
            self.assertEqual(second.state,whole.state);self.assertEqual(second.plane_magnitudes,whole.plane_magnitudes)
            for bad in ({**ids,'source_sha256':'bad'},{**ids,'settings_sha256':'bad'},{**ids,'helper_sha256':'bad'}):
                with self.assertRaises(ValueError):load_axisymmetric_checkpoint(path,state,**bad)
            with gzip.open(path,'rt') as f:payload=json.load(f)
            payload['axisymmetric_contact_magnitudes'][0]=float('nan')
            with gzip.open(path,'wt') as f:json.dump(payload,f)
            with self.assertRaises(ValueError):load_axisymmetric_checkpoint(path,state,**ids)
if __name__=='__main__':unittest.main()
