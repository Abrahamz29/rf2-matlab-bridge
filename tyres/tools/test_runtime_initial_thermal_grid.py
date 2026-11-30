import json
from pathlib import Path
import unittest

from tyres.reconstruction.runtime_initial_thermal_grid import initial_thermal_grid
from tyres.reconstruction.runtime_source_thermal import source_thermal_materials
from tyres.reconstruction.tgm_input import load_tgm


ROOT = Path(__file__).resolve().parents[2]
CAPTURE = ROOT / 'tyres/output/reconstruction/r1-native-sector-full-before-20261122/qsa-snapshot.json'


class InitialThermalGridTest(unittest.TestCase):
    def test_r1_static_state_matches_all_648_native_cells(self):
        capture = json.loads(CAPTURE.read_text(encoding='utf-8'))
        source = source_thermal_materials(load_tgm(capture['tgm']))
        native = capture['runtime_contacts']['sector_thermal_inputs']['states']
        initial = initial_thermal_grid(source, 348.04999999999995)
        self.assertEqual(len(initial), 648)
        for candidate, observed in zip(initial, native):
            self.assertEqual((candidate['angular_cell'], candidate['material_index']),
                             (observed['angular_cell'], observed['material_index']))
            for field in ('thickness_30', 'reciprocal_38', 'coefficients_40_58'):
                actual = observed[field]
                if isinstance(actual, list):
                    actual = tuple(actual)
                self.assertEqual(candidate[field], actual)
        # This snapshot is after runtime heating: only unchanged temperatures
        # can be checked against the initializer, not an entire cold grid.
        self.assertEqual(sum(a['temperatures'] == tuple(b['temperatures'])
                             for a, b in zip(initial, native)), 526)

    def test_rejects_missing_prepared_material(self):
        with self.assertRaises(ValueError):
            initial_thermal_grid({'materials': []}, 300.0)


if __name__ == '__main__':
    unittest.main()
