import copy
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'reconstruction'))
from lookup_query import query_lookup, AXIS_ORDER


class QueryTests(unittest.TestCase):
    def setUp(self):
        self.document = {'schema_version': 1, 'status': 'partial_reconstruction',
                         'axis_order': AXIS_ORDER,
                         'axes': {'GaugePressure': [100, 300], 'CarcassTemperature': [200, 400],
                                  'RotationSquared': [0, 10, 20]},
                         'table': [[float(100*p+10*t+r)]*52
                                   for p in range(2) for t in range(2) for r in range(3)]}

    def test_affine_midpoint_and_row_order(self):
        result = query_lookup(self.document, (200, 300, 15))
        self.assertEqual(result['runtime52'], [56.5]*52)
        self.assertEqual([c['row_index'] for c in result['corners']], [1,2,4,5,7,8,10,11])
        self.assertEqual([c['weight_float64'] for c in result['corners']], [.125]*8)
        self.assertEqual(result['node7'], [[56.5]*4]*7)
        self.assertEqual(result['polynomial_at_zero'], 56.5)

    def test_grid_boundary_and_no_mutation(self):
        original = copy.deepcopy(self.document)
        result = query_lookup(self.document, (300, 400, 20))
        self.assertEqual(result['runtime52'], [112.0]*52)
        self.assertEqual(self.document, original)

    def test_guards(self):
        for values in [(99,300,10), (200,401,10), (200,300,float('nan'))]:
            with self.assertRaises(ValueError): query_lookup(self.document, values)
        self.document['table'][0][0] = .1
        with self.assertRaises(ValueError): query_lookup(self.document, (200,300,10))

    def test_singleton_axes(self):
        for name in self.document['axes']: self.document['axes'][name] = [1]
        self.document['table'] = [[2.0]*52]
        result = query_lookup(self.document, (1,1,1))
        self.assertEqual(result['runtime52'], [2.0]*52)
        self.assertEqual([c['row_index'] for c in result['corners']], [0]*8)

    def test_load_variable_uses_separate_coefficient_path(self):
        for row in self.document['table']:row[8:12]=[.5,-.125,.03125,0.0]
        result=query_lookup(self.document,(200,300,15),contact_load_n=2.0)
        self.assertEqual(result['volume_law']['volume_m3'],.375)
        self.assertEqual(result['volume_law']['coefficient_units'],['m^3','m^3/N','m^3/N^2','m^3/N^3'])
        self.assertEqual(result['polynomial_at_zero'],.5)


if __name__ == '__main__': unittest.main()
