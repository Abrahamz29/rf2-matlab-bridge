from pathlib import Path
import json
import math
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_sector_pow import sector_power, LOG_WORDS, EXP_WORDS, LOWER_WORD


def float_word(word):
    return struct.unpack('<f', struct.pack('<I', word))[0]


class SectorPowerTests(unittest.TestCase):
    def test_constants_match_extracted_binary(self):
        path = Path(__file__).resolve().parents[2]/'references/rf2-reconstruction/runtime-sector-pow-constants.json'
        words = {int(row['bits'], 16) for row in json.loads(path.read_text())['constants']}
        self.assertTrue(set(LOG_WORDS+EXP_WORDS+(LOWER_WORD,)).issubset(words))

    def test_one_uses_native_polynomial_not_identity(self):
        r = sector_power(1.0, 1.0)
        self.assertEqual((r.logarithm, r.coordinate, r.integer_exponent, r.fraction), (0., 0., 0, 0.))
        self.assertEqual(r.value, float_word(0x3f7ffb19))
        self.assertNotEqual(r.value, 1.0)

    def test_integer_ties_obey_nearest_even(self):
        # log2 powers of two is exact in this bit decomposition.
        for coordinate, integer, fraction in [(1., 0, 1.), (2., 2, 0.), (-1., -2, 1.), (-2., -2, 0.)]:
            r = sector_power(2.0, coordinate)
            self.assertEqual((r.coordinate, r.integer_exponent, r.fraction), (coordinate, integer, fraction))

    def test_floor_and_zero_scale(self):
        r = sector_power(2., -200.)
        self.assertEqual(r.coordinate, float_word(LOWER_WORD))
        self.assertEqual((r.integer_exponent, r.scale_word, r.value), (-127, 0, 0.))
        self.assertGreater(sector_power(2., -126.).value, 0.)

    def test_zero_and_subnormal_are_bit_decomposed(self):
        zero = sector_power(0., 0.)
        self.assertEqual(zero.binary_exponent, -127)
        self.assertEqual(zero.value, float_word(0x3f7ffb19))
        sub = sector_power(float_word(1), 1.)
        self.assertEqual(sub.binary_exponent, -127)
        self.assertEqual(sub.mantissa, float_word(0x3f800001))

    def test_approximation_sanity_over_normal_domain(self):
        # Analytic sanity bound only, not a native-output oracle.
        for base in (.01, .5, 1., 2., 10., 100.):
            for exponent in (-.5, .25, .75, 1.5):
                expected = math.pow(base, exponent)
                self.assertLess(abs(sector_power(base, exponent).value/expected-1.), .001)

    def test_reject_unimplemented_environment_and_domain(self):
        for base, exponent in [(-1., 1.), (math.inf, 1.), (1., math.nan), (2., 200.)]:
            with self.assertRaises(ValueError): sector_power(base, exponent)
        with self.assertRaises(ValueError): sector_power(2., 1., rounding='toward_zero')


if __name__ == '__main__':
    unittest.main()
