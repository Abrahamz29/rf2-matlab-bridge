from pathlib import Path
import sys
import json
import unittest
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tyres/tools'))
from calibrate_source_qsa import SourceBackend
from tgm_input import load_tgm


class CalibrationBackendTests(unittest.TestCase):
    def test_real_source_zero_history_recalculation_and_two_steps(self):
        source=ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
        if not source.exists():self.skipTest('Local source absent')
        controls=json.loads((ROOT/'tyres/scenarios/qsa_source_single_step.json').read_text())
        controls.update(axisymmetric=False,fixed_pressure=True,pressure_pa=600.,carcass_temperature_k=250.,angular_speed_rad_s=400.,
                        plane_normal=(0.,1.,0.),plane_offset=-.27,damping=.9,time_scale_s=5e-6)
        backend=SourceBackend(load_tgm(source),4);state=backend.prepare(controls)
        self.assertEqual(state.state.step_counter,0xffffffff)
        self.assertTrue(all(all(v==0 for v in f) for f in state.state.forces))
        state,residual=backend.evaluate(state,controls,recalculate=True)
        self.assertEqual(residual,backend.evaluations[-1]['force_norm_sum'])
        self.assertGreater(residual,backend.evaluations[-1]['maximum_force_norm_diagnostic'])
        for _ in range(2):state,controls=backend.advance(state,controls)
        self.assertEqual(state.state.step_counter,1)
        self.assertEqual([s['refresh_rotations'] for s in backend.steps],[True,False])
        self.assertEqual(controls['ramp'],.0004)


if __name__=='__main__':unittest.main()
