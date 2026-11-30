import unittest
from dataclasses import replace
from pathlib import Path
from tyres.reconstruction.runtime_source_thermal import depth_coefficients,reader_damping_heat_energy,source_thermal_materials
from tyres.reconstruction.tgm_input import Assignment,Section,load_tgm

class ThermalSourceTests(unittest.TestCase):
    def test_mirror_section_is_rejected_before_thermal_construction(self):
        source=Path(__file__).resolve().parents[1]/'cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
        if not source.exists():self.skipTest('Local R1 unavailable')
        model=load_tgm(source)
        mirror=Section(len(model.sections),'MirrorNodesAbove',1,
                       ('[MirrorNodesAbove]',),(Assignment(2,'ComplementPlyAngles','1'),))
        with self.assertRaisesRegex(ValueError,'Mirror/inlay'):
            source_thermal_materials(replace(model,sections=model.sections+(mirror,)))

    def test_reader_legacy_damping_heat_order(self):
        zero=(0.0,0.0,0.0)
        self.assertEqual(reader_damping_heat_energy(zero),zero)
        self.assertEqual(reader_damping_heat_energy(zero,legacy_include=1.0),(1.0,1.0,0.0))
        self.assertEqual(reader_damping_heat_energy(zero,legacy_include=0.0),zero)
        self.assertEqual(reader_damping_heat_energy((0.0,0.5,0.0),legacy_include=1.0),
                         (0.0,0.5,0.0))
        self.assertEqual(reader_damping_heat_energy(zero,legacy_include=1.0,
                         explicit_heat=(1.0,0.35,0.85)),(1.0,0.35,0.85))
        with self.assertRaises(ValueError):
            reader_damping_heat_energy(zero,explicit_heat=(1.0,0.35))

    def test_unit_geometry_capacity_and_depth_chain(self):
        r=depth_coefficients({hex(i*8):1. for i in range(31)},(1.,.35,.85))
        self.assertEqual(r['capacities'],(1.,.5,.5,1.,1.))
        self.assertEqual(r['fields'],{'0xf8':1.,'0x100':1.,'0x108':1.,'0x110':.35,'0x118':.85,
            '0x178':1.,'0x180':2.,'0x188':2.,'0x190':2.,'0x198':2.,'0x1a0':1.,'0x1a8':1.,'0x1b0':1.})
    def test_only_proven_transfer_fields_are_capped(self):
        f={hex(i*8):1. for i in range(31)};f['0xd0']=100.;f['0xf0']=100.
        r=depth_coefficients(f,(1.,1.,1.))['fields']
        self.assertEqual(r['0x178'],23.4375);self.assertEqual(r['0x1b0'],23.4375)
        self.assertEqual(r['0x180'],200.);self.assertEqual(r['0x188'],200.)

if __name__=='__main__':unittest.main()
