from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from preflight_loaded_contact_capture import preflight,EXPECTED_SOURCE


class PreflightTests(unittest.TestCase):
    def fixture(self):return dict(source_sha256=EXPECTED_SOURCE,tgm_sha256='r1',ui_flags={'run':0},
        realtime_controller=dict(test_mode=-2,pending_single_step=0,sample_rate=2400.,single_step_dt=1/2400.),
        runtime_contacts=dict(active_count=1,contacts=[dict(pool_index=2,active_index=0,candidate_depth_c0=.01,packed_states=1)]))
    def test_loaded(self):self.assertEqual(preflight(self.fixture(),'r1')['established_bristles'],1)
    def test_empty(self):
        d=self.fixture();d['runtime_contacts']=dict(active_count=0,contacts=[])
        with self.assertRaises(ValueError):preflight(d,'r1')
    def test_bootstrap_only(self):
        d=self.fixture();d['runtime_contacts']['contacts'][0]['packed_states']=0
        with self.assertRaises(ValueError):preflight(d,'r1')
    def test_automation_running(self):
        d=self.fixture();d['ui_flags']['run']=1
        with self.assertRaises(ValueError):preflight(d,'r1')


if __name__=='__main__':unittest.main()
