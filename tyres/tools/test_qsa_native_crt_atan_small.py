"""Compare bounded local ModMode CRT reconstruction to Windows CRT values."""
from __future__ import annotations

import ctypes
import math
from pathlib import Path
import random
import struct
import sys
import unittest

from tyres.reconstruction.qsa_native_crt_atan import (
    load_atan_table,
    atan2_non_nan_corner, atan2_observed, atan2_small_ratio,
    atan2_tiny_normal_ratio, atan2_positive_x_underflow,
)


PE = Path(r"C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\Bin64\rFactor2 Mod Mode.exe")


def _bits(value: float) -> bytes:
    return struct.pack("<d", value)


class SourceBranchIdentityTests(unittest.TestCase):
    """Branch boundaries and quadrant identities from 0x14055df6c.c."""

    def test_small_ratio_endpoints_and_quadrants(self):
        for ratio in (1e-8, 0.0625):
            angle = atan2_small_ratio(ratio, 1.0)
            self.assertAlmostEqual(angle, math.atan(ratio), delta=2e-16)
            self.assertEqual(_bits(atan2_small_ratio(-ratio, 1.0)), _bits(-angle))
            self.assertEqual(_bits(atan2_small_ratio(1.0, ratio)),
                             _bits(math.pi / 2 - angle))
            self.assertEqual(_bits(atan2_small_ratio(ratio, -1.0)),
                             _bits(3.1415926218032837 +
                                   (3.178650954705639e-08 - angle)))

    def test_axis_signed_zero_and_tiny_ratio(self):
        self.assertEqual(_bits(atan2_non_nan_corner(-0.0, 1.0)), _bits(-0.0))
        self.assertEqual(_bits(atan2_non_nan_corner(-0.0, -1.0)),
                         _bits(-math.pi))
        self.assertEqual(_bits(atan2_non_nan_corner(-1.0, 0.0)),
                         _bits(-math.pi / 2))
        self.assertEqual(_bits(atan2_tiny_normal_ratio(1e-9, 1.0)),
                         _bits(1e-9))

    def test_positive_x_rounded_underflow_branch(self):
        smallest = math.ldexp(1.0, -1074)
        self.assertEqual(_bits(atan2_positive_x_underflow(smallest, 2.0)),
                         _bits(smallest))
        self.assertEqual(_bits(atan2_positive_x_underflow(-smallest, 2.0)),
                         _bits(-smallest))
        self.assertEqual(_bits(atan2_positive_x_underflow(smallest, 3.0)),
                         _bits(0.0))
        self.assertEqual(_bits(atan2_positive_x_underflow(smallest, 1e308)),
                         _bits(0.0))


@unittest.skipUnless(sys.platform == "win32" and PE.exists(),
                     "Installed ModMode and Windows CRT required")
class SmallAtanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.native = ctypes.CDLL("msvcrt.dll").atan2
        cls.native.argtypes = (ctypes.c_double, ctypes.c_double)
        cls.native.restype = ctypes.c_double
        cls.table = load_atan_table(PE)

    def test_small_ratio_polynomial_and_quadrants(self):
        rng = random.Random(9)
        cases = [(a, b) for a in (1e-8, 0.0625, -1e-8, -0.0625)
                 for b in (1.0, -1.0)]
        cases += [(b, a) for a, b in cases]
        for scale in (1e-200, 1e-100, 1.0, 1e100, 1e200):
            for _ in range(100):
                small = rng.uniform(1e-4, 5e-2) * scale
                large = rng.uniform(0.9, 1.1) * scale
                cases.append((rng.choice((-1, 1)) * small,
                              rng.choice((-1, 1)) * large))
                cases.append((rng.choice((-1, 1)) * large,
                              rng.choice((-1, 1)) * small))
        for y, x in cases:
            with self.subTest(y=y, x=x):
                self.assertEqual(_bits(atan2_small_ratio(y, x)),
                                 _bits(self.native(y, x)))

    def test_zero_and_infinity_value_bits(self):
        values = (0.0, -0.0, 1.0, -1.0, math.inf, -math.inf)
        for y in values:
            for x in values:
                if y != 0.0 and x != 0.0 and math.isfinite(y) and math.isfinite(x):
                    continue
                with self.subTest(y=y, x=x):
                    self.assertEqual(_bits(atan2_non_nan_corner(y, x)),
                                     _bits(self.native(y, x)))
        with self.assertRaises(ValueError):
            atan2_non_nan_corner(float("nan"), 1.0)

    def test_tiny_normal_ratios(self):
        for exponent in (-1020, -800, -400, -100, 0, 100, 400, 800, 1000):
            for difference in (30, 45, 56, 60, 100, 500):
                if exponent - difference < -1022:
                    continue
                large = math.ldexp(.75, exponent)
                small = math.ldexp(.75, exponent - difference)
                for sign_y in (-1, 1):
                    for sign_x in (-1, 1):
                        for y, x in ((sign_y * small, sign_x * large),
                                     (sign_y * large, sign_x * small)):
                            with self.subTest(y=y, x=x):
                                self.assertEqual(_bits(atan2_tiny_normal_ratio(y, x)),
                                                 _bits(self.native(y, x)))

    def test_composed_observed_branches(self):
        rng = random.Random(17)
        cases = [(rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0))
                 for _ in range(300)]
        cases += [(math.ldexp(rng.choice((-1, 1)) * rng.uniform(.5, 1.0),
                             rng.randrange(-1000, 1000)),
                   math.ldexp(rng.choice((-1, 1)) * rng.uniform(.5, 1.0),
                             rng.randrange(-1000, 1000)))
                  for _ in range(1000)]
        scales = (5e-324, 1e-320, 1e-308, 1e-200, 1.0, 1e200, 1e308)
        cases += [(sy * a, sx * b) for sy in (-1, 1) for sx in (-1, 1)
                  for a in scales for b in scales]
        for y, x in cases:
            with self.subTest(y=y, x=x):
                self.assertEqual(_bits(atan2_observed(y, x, self.table)),
                                 _bits(self.native(y, x)))

    def test_subnormal_rescaling_and_underflow(self):
        exponents = (-1074, -1060, -1022, -1000, -50, 0, 1000)
        for ey in exponents:
            for ex in exponents:
                for sy in (-1, 1):
                    for sx in (-1, 1):
                        y = sy * math.ldexp(1.0, ey)
                        x = sx * math.ldexp(1.0, ex)
                        with self.subTest(y=y, x=x):
                            self.assertEqual(_bits(atan2_observed(y, x, self.table)),
                                             _bits(self.native(y, x)))
        rng = random.Random(131)
        for _ in range(1024):
            y = math.ldexp(rng.choice((-1, 1)) * rng.uniform(.5, 1.0),
                           rng.randrange(-1073, 1024))
            x = math.ldexp(rng.choice((-1, 1)) * rng.uniform(.5, 1.0),
                           rng.randrange(-1073, 1024))
            with self.subTest(y=y, x=x):
                self.assertEqual(_bits(atan2_observed(y, x, self.table)),
                                 _bits(self.native(y, x)))


if __name__ == "__main__":
    unittest.main()
