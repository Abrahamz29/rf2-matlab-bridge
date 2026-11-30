"""Scalar versus tuple source-field admission for initial segments."""
from types import SimpleNamespace
import unittest

from tyres.tools.compare_r1_initial_segments import _field


def model_with(raw: str, name: str = 'RealtimeCamberLimit'):
    assignment = SimpleNamespace(key=name, raw_value=raw)
    section = SimpleNamespace(name='QuasiStaticAnalysis', assignments=(assignment,))
    return SimpleNamespace(sections=(section,))


class InitialSegmentSourceFieldTest(unittest.TestCase):
    def test_scalar_realtime_camber_limit(self):
        self.assertEqual(_field(model_with('15.0'), 'QuasiStaticAnalysis',
                                'RealtimeCamberLimit', 1), (15.0,))

    def test_parenthesized_one_value_stays_a_tuple(self):
        self.assertEqual(_field(model_with('(15.0)'), 'QuasiStaticAnalysis',
                                'RealtimeCamberLimit', 1), (15.0,))

    def test_wrong_tuple_width_is_rejected(self):
        with self.assertRaises(ValueError):
            _field(model_with('(15.0, 16.0)'), 'QuasiStaticAnalysis',
                   'RealtimeCamberLimit', 1)


if __name__ == '__main__':
    unittest.main()
