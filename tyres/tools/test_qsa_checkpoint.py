from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from tyres.tools import test_qsa_step as step_fixture
from tyres.tools.run_qsa_relaxation import read_checkpoint,write_checkpoint
from tyres.reconstruction.qsa_relaxation_driver import run_relaxation
from tyres.reconstruction.qsa_step import GasSettings


class CheckpointTests(unittest.TestCase):
    def test_split_trajectory_matches_uninterrupted_with_rotation_refresh(self):
        state,inputs=step_fixture.StepTests().fixture()
        velocity=tuple((i*.0001,0.,0.) for i in range(len(state.positions)))
        state=replace(state,velocities=velocity,step_counter=30)
        args=dict(assembly_inputs=inputs,gas=GasSettings(True,0.,0.,0.,0.),step_factor=1.,
                  time_scale=.001,stop_on_convergence=False)
        whole=run_relaxation(state,max_steps=4,**args)
        first=run_relaxation(state,max_steps=2,**args)
        self.assertEqual(first.state.step_counter,32)
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'state.json.gz'
            metadata=dict(source_sha256='source',settings_sha256='settings',observation_mode='integration')
            write_checkpoint(path,first.state,iteration=2,**metadata)
            resumed,iteration=read_checkpoint(path,state,**metadata)
            self.assertEqual(iteration,2)
            self.assertEqual(resumed,first.state)
            second=run_relaxation(resumed,max_steps=2,**args)
            self.assertEqual(second.state,whole.state)
            with self.assertRaises(ValueError):
                read_checkpoint(path,state,**dict(metadata,settings_sha256='different'))
            with self.assertRaises(ValueError):
                read_checkpoint(path,state,**dict(metadata,observation_mode='recompute'))


if __name__=='__main__':unittest.main()
