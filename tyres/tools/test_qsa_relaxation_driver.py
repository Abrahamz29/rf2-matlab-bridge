from dataclasses import replace
import gzip
import json
from pathlib import Path
import tempfile
import unittest
from tyres.tools import test_qsa_step as step_tests
from tyres.reconstruction.qsa_step import GasSettings,nonaxisymmetric_step
from tyres.reconstruction.qsa_relaxation_driver import run_relaxation,refresh_observation
from tyres.tools.run_qsa_relaxation import write_checkpoint
from tyres.reconstruction.qsa_source_state import prepare_source_state
from tyres.reconstruction.tgm_input import load_tgm

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'


class DriverTests(unittest.TestCase):
    def fixture(self):return step_tests.StepTests().fixture()

    def test_bounded_reuse_matches_explicit_steps(self):
        state,inputs=self.fixture();gas=GasSettings(True,10.,0.,298.15,0.)
        manual=state
        for _ in range(3):manual=nonaxisymmetric_step(manual,assembly_inputs=inputs,gas=gas,step_factor=.1,time_scale=1e-5,capture_stages=False).state
        marks=[]
        run=run_relaxation(state,assembly_inputs=inputs,gas=gas,max_steps=3,step_factor=.1,time_scale=1e-5,
                           stop_on_convergence=False,checkpoint_every=2,on_checkpoint=lambda i,s,row:marks.append((i,s.step_counter)))
        self.assertEqual(run.state,manual);self.assertEqual(marks,[(2,2)])
        self.assertEqual(run.stop_reason,'step_limit');self.assertEqual(len(run.trace),3)
        self.assertIs(run.state.masses,state.masses)

    def test_recompute_observation_updates_history(self):
        state,inputs=self.fixture();gas=GasSettings(True,100.,0.,298.15,0.)
        first=nonaxisymmetric_step(state,assembly_inputs=inputs,gas=gas,step_factor=1,time_scale=.001,capture_stages=False).state
        observed,_,_=refresh_observation(first,assembly_inputs=inputs,gas=gas)
        run=run_relaxation(state,assembly_inputs=inputs,gas=gas,max_steps=1,step_factor=1,time_scale=.001,observation_mode='recompute',stop_on_convergence=False)
        self.assertEqual(run.state,observed)
        self.assertNotEqual(observed.forces,first.forces)

    def test_convergence_stop_and_empty_bound(self):
        state,inputs=self.fixture();gas=GasSettings(True,0.,0.,298.15,0.)
        run=run_relaxation(state,assembly_inputs=inputs,gas=gas,max_steps=20,step_factor=0,time_scale=1)
        self.assertEqual(len(run.trace),1);self.assertTrue(run.converged)
        self.assertEqual(run.stop_reason,'native_completion_metric')
        empty=run_relaxation(state,assembly_inputs=inputs,gas=gas,max_steps=0,step_factor=1,time_scale=1)
        self.assertEqual(empty.state,state);self.assertEqual(empty.trace,())

    def test_noncontact_guard_and_checkpoint_contents(self):
        state,inputs=self.fixture();gas=GasSettings(True,0.,0.,298.15,0.)
        with self.assertRaises(ValueError):run_relaxation(replace(state,plane_offset=1),assembly_inputs=inputs,gas=gas,max_steps=1,step_factor=1,time_scale=1,noncontact_only=True)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'state.json.gz'
            write_checkpoint(path,state,iteration=0,source_sha256='source',settings_sha256='settings',observation_mode='integration')
            with gzip.open(path,'rt') as stream:data=json.load(stream)
        self.assertEqual(data['step_counter'],state.step_counter)
        self.assertEqual(data['source_sha256'],'source')
        self.assertEqual(data['bulk_rotations'][0][0][0],list(state.bulk_groups[0][0].tetra_records[0].rotation))

    @unittest.skipUnless(SOURCE.exists(),'Local R1 source fixture unavailable')
    def test_reusable_source_state_and_two_steps(self):
        settings=json.loads((ROOT/'tyres/scenarios/qsa_source_relaxation32.json').read_text())
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'coarse.tgm'
            path.write_text(SOURCE.read_text(encoding='utf-8-sig').replace('NumSections=210','NumSections=4',1),encoding='utf-8')
            prepared=prepare_source_state(load_tgm(path).require_valid(),settings)
        self.assertFalse(prepared.transition_is_override)
        run=run_relaxation(prepared.state,assembly_inputs=prepared.assembly_inputs,gas=prepared.gas,max_steps=2,
                           step_factor=settings['step_factor'],time_scale=settings['time_scale_s'],stop_on_convergence=False)
        self.assertEqual(len(run.state.positions),69*2*4)
        self.assertEqual([row['native_step_counter'] for row in run.trace],[0,1])
        self.assertEqual(len(run.trace),2)


if __name__=='__main__':unittest.main()
