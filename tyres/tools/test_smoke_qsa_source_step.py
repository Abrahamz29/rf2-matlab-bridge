import json
import math
from pathlib import Path
import tempfile
import unittest
from tyres.tools.smoke_qsa_source_step import run_smoke,validate_settings,_profile_coefficients

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'


class SourceStepSmokeTests(unittest.TestCase):
    def settings(self):return json.loads((ROOT/'tyres/scenarios/qsa_source_single_step.json').read_text())

    def test_explicit_settings_validation(self):
        validate_settings(self.settings())
        for key,value in (('step_counter',-1),('ramp',math.nan),('auto_damping',1)):
            settings=self.settings();settings[key]=value
            with self.assertRaises(ValueError):validate_settings(settings)
        settings=self.settings();del settings['gas']
        with self.assertRaises(ValueError):validate_settings(settings)

    def test_coefficients_explicit(self):
        self.assertEqual(_profile_coefficients(2,3,'test'),(2,2,2))
        with self.assertRaises(ValueError):_profile_coefficients([1,2],3,'test')
        with self.assertRaises(ValueError):_profile_coefficients(-1,3,'test')

    @unittest.skipUnless(SOURCE.exists(),'Local R1 source fixture not present')
    def test_source_only_coarse_mesh_connected_step(self):
        # Reduce sections explicitly in temporary input for a fast integration
        # check; this is not the original R1 mesh or a physical calibration.
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'coarse-smoke.tgm'
            text=SOURCE.read_text(encoding='utf-8-sig').replace('NumSections=210','NumSections=4',1)
            source.write_text(text,encoding='utf-8')
            report=run_smoke(source,self.settings())
        self.assertTrue(report['finite']);self.assertFalse(report['native_snapshot_inputs'])
        self.assertEqual(report['state_nodes'],69*2*4)
        self.assertEqual(report['next_step_counter'],1)
        self.assertEqual(report['effective_dt_s'],(.13*7e-7)*.0002)
        self.assertEqual(report['measured_contact_load_n'],0)
        self.assertEqual(report['pressure_pa'],246325.)
        self.assertLess(max(map(abs,report['momentum_balance_error'])),1e-18)

    @unittest.skipUnless(SOURCE.exists(),'Local R1 source fixture not present')
    def test_source_contact_and_native_250k_extrapolation(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'coarse-loaded-smoke.tgm'
            source.write_text(SOURCE.read_text(encoding='utf-8-sig').replace('NumSections=210','NumSections=4',1),encoding='utf-8')
            settings=self.settings();settings.update(carcass_temperature_k=250.,plane_stiffness='source_tread',plane_normal=[0.,1.,0.],plane_offset=-.28)
            report=run_smoke(source,settings)
        self.assertTrue(report['finite'])
        self.assertGreater(report['measured_contact_load_n'],0)
        self.assertGreater(report['plane_stiffness_range'][0],0)
        self.assertLess(report['bulk_thermal_scale_range'][1],1)


if __name__=='__main__':unittest.main()
