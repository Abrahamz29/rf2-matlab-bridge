from dataclasses import replace
from pathlib import Path
import math
import unittest
from tyres.reconstruction.tgm_input import load_tgm, Assignment, Section
from tyres.reconstruction.runtime_source_area import source_material_areas

ROOT = Path(__file__).resolve().parents[2]
SPORT = ROOT/'tyres/cache/tgm/BFGoodrich_g-ForceSport_195-55-R15x7__c42149d61e12.tgm'


class SourceAreaTests(unittest.TestCase):
    def test_actual_modern_slick_source(self):
        model = load_tgm(ROOT/'tyres/cache/tgm/M 30-65-18x12 Slick S7H 2009__e8a52ab965a8.tgm')
        report = source_material_areas(model)
        self.assertTrue(report['source_constants']['spring_per_area'])
        self.assertTrue(report['source_constants']['damper_per_area'])
        for row in report['descriptors']:
            self.assertGreater(row['trace']['area'], 0)
            self.assertEqual(row['spring_constants']['material_1d8'], 2/row['trace']['area'])

    def test_withheld_sport_geometry(self):
        report = source_material_areas(load_tgm(SPORT))
        rows = report['descriptors']
        self.assertEqual(len(rows), 7)
        self.assertTrue(all(math.isfinite(row['trace']['area']) and row['trace']['area'] > 0 for row in rows))
        for a, b in zip(rows, reversed(rows)):
            self.assertAlmostEqual(a['trace']['area'], b['trace']['area'], places=16)
        for row in rows:
            self.assertEqual(row['trace']['width'], (row['width_a0']-row['width98'])+row['width98'])

    def test_explicit_modern_flags_use_full_descriptor_area(self):
        model = load_tgm(SPORT)
        sections = tuple(replace(s, assignments=s.assignments+(
            Assignment(0, 'BaseSpringPerUnitArea', '(29000,17600,38175)'),
            Assignment(0, 'BaseDamperPerUnitArea', '(1.15,1.1,1.15)')))
            if s.name == 'Realtime' else s for s in model.sections)
        report = source_material_areas(replace(model, sections=sections))
        for row in report['descriptors']:
            area = row['trace']['area']
            self.assertEqual(row['spring_constants']['material_1d8'], 2/area)
            self.assertEqual(row['spring_constants']['material_1e0'], 2/(1.15*area))

    def test_missing_camber_is_explicitly_rejected(self):
        model = load_tgm(SPORT)
        sections = tuple(replace(s, assignments=tuple(a for a in s.assignments if a.key != 'RealtimeCamberLimit')) for s in model.sections)
        with self.assertRaisesRegex(ValueError, 'RealtimeCamberLimit'):
            source_material_areas(replace(model, sections=sections))

    def test_mirror_section_is_rejected_before_area_calculation(self):
        model = load_tgm(SPORT)
        mirror = Section(len(model.sections), 'MirrorNodesAbove', 0, (),
                         (Assignment(0, 'ComplementPlyAngles', '1'),))
        with self.assertRaisesRegex(ValueError, 'Mirror/inlay'):
            source_material_areas(replace(model, sections=model.sections + (mirror,)))


if __name__ == '__main__':
    unittest.main()
