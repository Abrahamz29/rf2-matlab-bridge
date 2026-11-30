from pathlib import Path
import sys
import math
import unittest
from dataclasses import replace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tyres/reconstruction')]
from qsa_source_init import ply_schedule,ply_schedule_with_volume_mode,initialize_source
from tgm_input import load_tgm


class SourceInitTests(unittest.TestCase):
    def test_real_material_extrapolates_below_axis(self):
        from qsa_material import native_material_table,MaterialTable
        rows=[f.values for f in self.reference().nodes[0].fields if f.key=='BulkMaterial']
        actual=native_material_table(rows).sample(250.)
        fraction=(250.-rows[0][0])*(1./(rows[1][0]-rows[0][0]))
        expected=tuple((b-a)*fraction+a for a,b in zip(rows[0][1:],rows[1][1:]))
        self.assertLess(actual.fraction,0.)
        self.assertEqual(actual.values,expected)
        self.assertNotEqual(actual.values,MaterialTable(rows).sample(250.).values)
        result=initialize_source(self.reference(),temperature=250.,section_count=3)
        self.assertTrue(all(math.isfinite(v) and v>0 for v in result['masses']))

    def reference(self):
        source=ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
        if not source.exists():self.skipTest('Local reference absent')
        return load_tgm(source)

    def test_admission_dimensions_temperature_and_mirror(self):
        model=self.reference()
        for key in ('section_count','layer_count'):
            for invalid in (0,-1,2.5,True,float('inf')):
                with self.subTest(key=key,value=invalid),self.assertRaises(ValueError):initialize_source(model,**{key:invalid})
        with self.assertRaises(NotImplementedError):initialize_source(model,layer_count=1)
        for invalid in (0,-1,float('nan')):
            with self.assertRaises(ValueError):initialize_source(model,temperature=invalid)
        from tgm_input import Assignment, Section
        section=model.sections[0]
        altered=replace(model,sections=(replace(section,assignments=section.assignments+(Assignment(1,'MirrorNodesAbove','1'),)),)+model.sections[1:])
        with self.assertRaises(NotImplementedError):initialize_source(altered)
        mirror_section=Section(len(model.sections),'MirrorNodesAbove',1,
                               ('[MirrorNodesAbove]',),
                               (Assignment(2,'ComplementPlyAngles','1'),))
        with self.assertRaises(NotImplementedError):
            initialize_source(replace(model,sections=model.sections+(mirror_section,)))

    def test_opposite_link_endpoint_order(self):
        from qsa_initialization import finalize_link
        def distinguish(*args):
            return replace(finalize_link(*args),rest_length_a=1.,rest_length_b=2.)
        with patch('qsa_source_init.finalize_link',side_effect=distinguish):
            result=initialize_source(self.reference(),section_count=3)
        self.assertEqual((result['links'][0,1].rest_length_a,result['links'][0,1].rest_length_b),(1,2))
        self.assertEqual((result['links'][1,5].rest_length_a,result['links'][1,5].rest_length_b),(2,1))

    def test_schedule_flags_and_endpoints(self):
        lengths=(1.,)*8;weights=(1.,)*8
        self.assertEqual(ply_schedule(0,0,lengths,weights),())
        self.assertEqual(ply_schedule(0,2,lengths,weights),((0,1.),(1,0.)))
        self.assertEqual(ply_schedule(math.pi,1,lengths,weights),((7,0.),(0,1.)))
        self.assertEqual(ply_schedule(math.pi/2,3,lengths,weights),((2,1.),(3,0.),(6,1.),(7,0.)))

    def test_schedule_preserves_native_current_volume_branch(self):
        lengths=(1.,)*8;weights=(1.,)*8
        self.assertEqual(ply_schedule_with_volume_mode(0.,2,lengths,weights),
                         ((0,1.,True),(1,0.,True)))
        self.assertEqual(ply_schedule_with_volume_mode(math.pi/2,2,lengths,weights),
                         ((2,1.,False),(3,0.,False)))
        self.assertTrue(all(not divide for _,_,divide in
                            ply_schedule_with_volume_mode(0.,1,lengths,weights)))

    def test_r1_independent_native_reference(self):
        source=ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
        if not source.exists():self.skipTest('Local reference absent')
        result=initialize_source(load_tgm(source))
        total=0.
        for mass in result['masses']:total+=mass
        self.assertEqual(total,8.409968908207121)
        self.assertEqual(result['links'][(0,0)].tension_stiffness,51939412.86897859)
        self.assertEqual(len(result['masses']),28980)
        self.assertEqual(len(result['links']),546)


if __name__=='__main__':unittest.main()
