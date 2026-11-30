"""ModMode finite-angle CRT sine/cosine for QSA section angles.

Scoped to nonnegative angles below 2*pi. The arithmetic matches captured
210-section Fy and independent 72-section native references; other inputs
remain outside the measured parity set.
"""
from __future__ import annotations

import math
import struct


def _exp(value: float) -> int:
    return struct.unpack("<Q", struct.pack("<d", abs(value)))[0] >> 52


def _sin_poly(r: float, tail: float) -> float:
    z = r * r
    high = ((z * 1.5918144304485914e-10 + -2.5051132068021698e-08) * z
            + 2.7557316103728802e-06) * z * z * z
    low = (z * -0.00019841269836761127 + 0.00833333333333095) * z + -0.16666666666666666
    poly = high + low
    return tail + (r * z * poly - z * 0.5 * tail) + r


def _cos_poly(r: float, tail: float) -> float:
    z = r * r
    return (((z * 2.4801587298767044e-05 + -0.0013888888888887398) * z
             + 0.041666666666666664
             + ((z * -1.138263981623609e-11 + 2.0876146382372144e-09) * z
                + -2.755731727234489e-07) * z * z * z) * (z * z)
            + ((((z * 0.5 - 1.0) + 1.0) - z * 0.5) - tail * r)) - (z * 0.5 - 1.0)


def _reduce(angle: float) -> tuple[int, float, float, int]:
    n = int(angle * 0.6366197723675814 + 0.5)
    q = float(n)
    high = angle - q * 1.5707963267341256
    tail = q * 6.077100506506192e-11
    rem = high - tail
    exponent = _exp(rem)
    first = high
    if _exp(angle) - exponent > 15:
        first = high - q * 6.077100506303966e-11
        tail = q * 2.0222662487959506e-21 - ((high - first) - q * 6.077100506303966e-11)
        rem = first - tail
    tail = (first - rem) - tail
    return n, rem, tail, exponent


def sin_cos(angle: float) -> tuple[float, float]:
    """Return the reconstructed CRT pair for a finite QSA section angle."""
    if not math.isfinite(angle) or not 0.0 <= angle < math.tau:
        raise ValueError("Expected finite nonnegative QSA section angle below 2*pi")
    if struct.unpack("<Q", struct.pack("<d", angle))[0] < 0x3fe921fb54442d19:
        z = angle * angle
        sine = angle + angle * z * (((z * 1.5918144304485914e-10
                                     + -2.5051132068021698e-08) * z
                                    + 2.7557316103728802e-06) * z * z * z
                                   + (z * -0.00019841269836761127
                                      + 0.00833333333333095) * z
                                   + -0.16666666666666666) if angle >= 2.0 ** -13 else angle
        if angle >= 2.0 ** -13:
            z2 = z * z
            main = z * -0.5 + 1.0
            cosine = ((1.0 - main) + z * -0.5
                      + (z * -0.0013888888888887398 + 0.041666666666666664) * z2
                      + (z * -2.755731727234489e-07 + 2.4801587298767044e-05) * z2 * z2
                      + z2 * z2 * z2 * (z * -1.138263981623609e-11
                                       + 2.0876146382372144e-09) + main)
        else:
            cosine = 1.0 if angle < 2.0 ** -27 else 1.0 - angle * angle * 0.5
        return sine, cosine
    n, rem, tail, exponent = _reduce(angle)
    if exponent < 0x3f2:
        if exponent < 0x3df:
            sine_core = 1.0 if n & 1 else rem
            cosine_core = 1.0 if not n & 1 else rem
        else:
            sine_core = (rem - rem * 0.16666666666666666 * rem * rem
                         if not n & 1 else 1.0 - rem * rem * 0.5)
            cosine_core = (1.0 - rem * rem * 0.5 if not n & 1
                           else rem - rem * 0.16666666666666666 * rem * rem)
    else:
        sine_core = _cos_poly(rem, tail) if n & 1 else _sin_poly(rem, tail)
        cosine_core = _sin_poly(rem, tail) if n & 1 else _cos_poly(rem, tail)
    if n >> 1 & 1:
        sine_core = -sine_core
    if (n + 1) & 2:
        cosine_core = -cosine_core
    return sine_core, cosine_core
