import unittest
from types import SimpleNamespace
from tyres.reconstruction.runtime_source_constants import adhesion_rates, source_spring_constants, descriptor_area, resolve_source_constants
from tyres.reconstruction.runtime_bristle_inputs import prepare_spring_damping


class SourceConstantsTests(unittest.TestCase):
    def test_constructor_and_reader_order(self):
        rows = [('TreadSpringXPerUnitArea', '(10,1,2,3)'),
                ('TemporaryBristleSpring', '(29000,17600,38175)'),
                ('TemporaryBristleDamper', '(1.15,1.1,1.15)')]
        assignments = [SimpleNamespace(line=i+1,key=key,raw_value=value) for i,(key,value) in enumerate(rows)]
        model = SimpleNamespace(require_valid=lambda: None, sha256='test',
                                sections=[SimpleNamespace(name='Realtime', assignments=assignments)])
        resolved = resolve_source_constants(model)
        self.assertEqual(resolved['source']['TreadSpringXPerUnitArea'], (29000,1,2,3))
        self.assertTrue(resolved['spring_per_area'])
        self.assertFalse(resolved['damper_per_area'])
        self.assertEqual(resolved['source']['TemporaryBeltDamper'], (3.4028234663852886e38,)*2)
        self.assertEqual(resolved['source']['BaseDamperPerUnitArea'], (1.15,1.1,1.15))

    def test_descriptor_area_trace(self):
        trace = descriptor_area(outer_radii=(.3, .4), inner_radii=(.2, .3),
                                fraction=.5, size_y=1, width98=.01, width_a0=.02)
        self.assertEqual(trace['outer_radius'], .35)
        self.assertEqual(trace['area'], ((trace['outer_arc']-trace['inner_arc'])+trace['inner_arc'])*trace['width'])

    def source(self):
        return {'SpringConditions': (2, 3, 4), 'BeltSpringX': (100, 1, 2, 3),
                'BeltSpringZ': (200, 2, 3, 4), 'TreadSpringXPerUnitArea': (300, 3, 4, 5),
                'TreadSpringZPerUnitArea': (400, 4, 5, 6),
                'TemporaryBeltDamper': (2, 4), 'BaseDamperPerUnitArea': (5, 99, 10)}

    def test_reference_conditions_and_downstream(self):
        constants = source_spring_constants(self.source(), material_area=.25,
                                           spring_per_area=True, damper_per_area=True)
        self.assertEqual(constants['affine_f90'], (80, 1, 2, 3))
        self.assertEqual(constants['material_1d8'], 8)
        self.assertEqual(constants['material_1e0'], 1.6)
        output = prepare_spring_damping(previous_f88=2, pressure=2, temperature=3,
                                       rotation_squared=4, **constants)
        self.assertEqual(output['affine_values'], (100, 200, 300, 400))
        self.assertEqual(output['1f0'], 1 / (8 / 300 + 2 / 100))

    def test_legacy_flags_do_not_scale_area(self):
        constants = source_spring_constants(self.source(), material_area=.25,
                                           spring_per_area=False, damper_per_area=False)
        self.assertEqual((constants['material_1d8'], constants['material_1e0'], constants['material_1e8']),
                         (2, .4, .2))

    def test_unused_area_can_be_absent(self):
        constants = source_spring_constants(self.source(), material_area=None,
                                           spring_per_area=False, damper_per_area=False)
        self.assertEqual(constants['material_1d8'], 2)
        for spring, damper in ((True, False), (False, True), (True, True)):
            with self.assertRaises(ValueError):
                source_spring_constants(self.source(), material_area=None,
                                        spring_per_area=spring, damper_per_area=damper)

    def test_rate_first_entry_and_floor(self):
        rates = adhesion_rates((2, 17, 999), (0, 19, 777))
        self.assertEqual(rates['748'], .6931471805599453 / 2)
        self.assertEqual(rates['750'], .6931471805599453 / 1e-9)
        self.assertEqual(adhesion_rates((-1, 0, 0), (1, 0, 0))['748'], rates['750'])

    def test_missing_defaults_and_nonfinite_rejected(self):
        with self.assertRaises(KeyError):
            source_spring_constants({}, material_area=1, spring_per_area=False, damper_per_area=False)
        with self.assertRaises(ValueError):
            adhesion_rates((float('nan'), 0, 0), (1, 0, 0))


if __name__ == '__main__':
    unittest.main()
