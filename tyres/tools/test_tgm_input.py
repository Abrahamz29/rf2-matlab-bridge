from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tyres.reconstruction.tgm_input import load_tgm, strict_numbers

PREFIX = "[QuasiStaticAnalysis]\nNumNodes=2\nGaugePressure=100000\nCarcassTemperature=300\nRotationSquared=0\n"


class InputTests(unittest.TestCase):
    def parse(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'input.tgm'
            path.write_text(text)
            return load_tgm(path)

    def test_repeated_labels_and_materials_preserve_provenance(self):
        text = PREFIX + '[Node] // 0\nGeometry=(0,-0.3,0.01)\nBulkMaterial=(273,1100,1e6,0.4,1,1000,0.2)\nBulkMaterial=(373,1000,2e6,0.4,1,1000,0.2)\nPlyParams=(45,0.001,3)\n[Node] // 0\nGeometry=(0.1,-0.2,0.02)\n'
        model = self.parse(text).require_valid()
        self.assertEqual(len(model.nodes), 2)
        self.assertEqual(model.nodes[0].geometry, (0, -.3, .01))
        self.assertEqual(model.nodes[0].fields[0].line, 7)
        self.assertEqual(sum(field.key == 'BulkMaterial' for field in model.nodes[0].fields), 2)
        self.assertEqual(model.axes['GaugePressure'], (100000,))
        self.assertEqual(model.axis_fields['GaugePressure'][0].line, 3)

    def test_no_decimal_repair(self):
        model = self.parse(PREFIX + '[Node]\nGeometry=(0,1,-0,3,0,01)\n[Node]\nGeometry=(0,-0.3,0.01)\n')
        self.assertFalse(model.valid)
        self.assertIsNone(model.nodes[0].geometry)
        self.assertEqual(model.sections[1].assignments[0].raw_value, '(0,1,-0,3,0,01)')
        with self.assertRaises(ValueError): model.require_valid()

    def test_count_and_missing_geometry(self):
        model = self.parse(PREFIX + '[Node]\nTreadDepth=0.01\n')
        self.assertEqual({issue.key for issue in model.issues}, {'NumNodes', 'Geometry'})

    def test_strict_tokens(self):
        for raw in ('nan', 'inf', '1e999', '1,5', '0x10'):
            with self.assertRaises(ValueError): strict_numbers(raw)
        with self.assertRaises(ValueError): strict_numbers('(1,,3)', 3)

    def test_duplicate_axis_rejected(self):
        model = self.parse(PREFIX.replace('GaugePressure=100000', 'GaugePressure=100000\nGaugePressure=100000') + '[Node]\nGeometry=(0,0,0)\n[Node]\nGeometry=(0,0,0)\n')
        self.assertIn('GaugePressure', [issue.key for issue in model.issues])

    def test_local_reference_admission(self):
        cases = [('BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm', True),
                 ('BFGoodrich_g-ForceSport_195-55-R15x7__c42149d61e12.tgm', True),
                 ('G_9.2-20.0-13x10_Soft_Slick_1975__f668b0a5ab53.tgm', False)]
        checked = 0
        for name, expected in cases:
            path = ROOT / 'tyres/cache/tgm' / name
            if not path.exists(): continue
            checked += 1
            model = load_tgm(path)
            self.assertEqual(model.valid, expected, [issue for issue in model.issues[:3]])
            if not expected:
                self.assertEqual(sum(issue.key == 'Geometry' for issue in model.issues), 75)
        if not checked: self.skipTest('Local proprietary reference cache unavailable')


if __name__ == '__main__':
    unittest.main()
