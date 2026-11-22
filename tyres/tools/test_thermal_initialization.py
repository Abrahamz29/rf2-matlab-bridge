from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tyres.reconstruction.thermal_initialization import (
    prepare_wlf, prepare_wlf_from_tgm, initialize_temperature_layers,
    WLF_READER_OFFSETS, WLF_RUNTIME_OFFSETS)


class ThermalInitializationTests(unittest.TestCase):
    def test_known_wlf_mapping(self):
        prepared=prepare_wlf((238.15,50,-8.86,51.5))
        self.assertEqual(WLF_READER_OFFSETS,(0x300,0x308,0x310,0x318))
        self.assertEqual(WLF_RUNTIME_OFFSETS,(0x7f0,0x7f8,0x800))
        self.assertEqual(prepared.runtime_fields,{0x7f0:288.15,0x7f8:-8.86,0x800:101.5})

    def test_temperature_grid_double_precision(self):
        temperature=348.1234567890123
        state=initialize_temperature_layers(temperature)
        self.assertEqual(len(state.temperatures_k),9)
        self.assertTrue(all(len(region)==72 for region in state.temperatures_k))
        self.assertTrue(all(len(station)==5 and all(value==temperature for value in station)
                            for region in state.temperatures_k for station in region))

    def test_invalid_values(self):
        for values in ((1,2,3),(1,2,3,float('nan')),(1e308,1e308,0,0)):
            with self.assertRaises(ValueError):prepare_wlf(values)
        for value in (0,-1,float('nan'),float('inf')):
            with self.assertRaises(ValueError):initialize_temperature_layers(value)

    def test_local_r1_source_provenance(self):
        path=ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
        if not path.exists():self.skipTest('Local proprietary source unavailable')
        result=prepare_wlf_from_tgm(path)
        self.assertEqual(result.runtime_values,(288.15,-8.86,101.5))
        self.assertEqual(result.source_sha256,'df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1')
        self.assertEqual(path.read_text().splitlines()[result.source_line-1],
                         'WLFParameters=(238.15,50,-8.86,51.5)')


if __name__=='__main__':unittest.main()
