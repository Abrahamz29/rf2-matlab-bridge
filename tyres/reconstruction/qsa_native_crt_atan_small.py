"""Small-ratio and non-NaN corner branches of ModMode CRT atan2.

This is deliberately separate from the proven table-branch helper. It covers
normal finite nonzero arguments whose reduced ratio is at most 1/16 and at
least 1e-8. It also covers the direct-ratio branch below 1e-8 for normal
finite inputs. Subnormal/underflow and NaN arguments remain outside the
contract; they follow distinct native branches. Only numerical results are
replayed, not the CRT floating-point status flags.
"""
from __future__ import annotations

import math
import struct

from tyres.reconstruction.qsa_native_crt_atan import AtanTable, atan2_table_branch

_PY_ATAN2 = math.atan2


def _truncate_low_32(value: float) -> float:
    bits = struct.unpack("<Q", struct.pack("<d", value))[0]
    return struct.unpack("<d", struct.pack("<Q", bits & 0xffffffff00000000))[0]


def atan2_small_ratio(y: float, x: float) -> float:
    """Instruction-ordered small-ratio branch for bounded ordinary inputs."""
    if not (math.isfinite(y) and math.isfinite(x)) or y == 0.0 or x == 0.0:
        raise ValueError("Finite nonzero arguments required")
    ay, ax = abs(y), abs(x)
    swapped = ax < ay
    numerator, denominator = (ax, ay) if swapped else (ay, ax)
    ratio = numerator / denominator
    if not (1e-8 <= ratio <= 0.0625 and
            numerator >= 2.0 ** -1022 and denominator >= 2.0 ** -1022):
        raise ValueError("Outside bounded normal small-ratio branch")
    ratio_sq = ratio * ratio
    ratio_high = _truncate_low_32(ratio)
    denominator_high = _truncate_low_32(denominator)
    correction = numerator - ratio_high * denominator_high
    correction -= (denominator - denominator_high) * ratio_high
    correction -= (ratio - ratio_high) * denominator
    correction /= denominator
    polynomial = 0.11110736283514526 - ratio_sq * 0.09002981028544979
    polynomial = 0.1428571356180717 - polynomial * ratio_sq
    polynomial = 0.19999999999393223 - polynomial * ratio_sq
    polynomial = 0.3333333333333317 - polynomial * ratio_sq
    correction -= polynomial * ratio_sq * ratio
    correction += ratio
    high = 0.0
    if swapped:
        high = 1.5707963267948966 - high
        correction = 6.123233995736766e-17 - correction
    if x < 0.0:
        high = 3.1415926218032837 - high
        correction = 3.178650954705639e-08 - correction
    result = high + correction
    return -result if y < 0.0 else result


def atan2_tiny_normal_ratio(y: float, x: float) -> float:
    """Reconstruct the no-polynomial tiny-ratio path for normal inputs."""
    if not (math.isfinite(y) and math.isfinite(x)) or y == 0.0 or x == 0.0:
        raise ValueError("Finite nonzero arguments required")
    ay, ax = abs(y), abs(x)
    numerator, denominator = (ax, ay) if ax < ay else (ay, ax)
    ratio = numerator / denominator
    if not (0.0 < ratio < 1e-8 and numerator >= 2.0 ** -1022):
        raise ValueError("Outside bounded normal tiny-ratio branch")
    if ax < ay:
        high = 1.5707963267948966
        correction = 6.123233995736766e-17 - ratio
    else:
        high = 0.0
        correction = ratio
    if x < 0.0:
        high = 3.1415926218032837 - high
        correction = 3.178650954705639e-08 - correction
    result = high + correction
    return -result if y < 0.0 else result


def atan2_non_nan_corner(y: float, x: float) -> float | None:
    """Return the native numerical result for zero/infinity input corners.

    Return ``None`` for ordinary finite nonzero inputs. NaN needs the native
    CRT error-handler path and is deliberately rejected.
    """
    if math.isnan(y) or math.isnan(x):
        raise ValueError("Native NaN error-handler path is not reconstructed")
    if y == 0.0:
        return y if math.copysign(1.0, x) > 0.0 else math.copysign(math.pi, y)
    if x == 0.0:
        return math.copysign(1.5707963267948966, y)
    if math.isinf(y):
        if math.isinf(x):
            value = 0.7853981633974483 if x > 0.0 else 2.356194490192345
            return math.copysign(value, y)
        return math.copysign(1.5707963267948966, y)
    if math.isinf(x):
        return math.copysign(0.0 if x > 0.0 else math.pi, y)
    return None


def atan2_observed(y: float, x: float, table: AtanTable) -> float:
    """Compose observed ordinary branches, with explicit tiny-ratio fallback.

    Subnormal/underflow fallbacks are intentionally not called bitwise native.
    They include exponent shortcuts and manual rounding not proven here.
    """
    corner = atan2_non_nan_corner(y, x)
    if corner is not None:
        return corner
    ay, ax = abs(y), abs(x)
    ratio = min(ay, ax) / max(ay, ax)
    if ratio <= 0.0625:
        if ratio >= 1e-8 and min(ay, ax) >= 2.0 ** -1022:
            return atan2_small_ratio(y, x)
        if ratio > 0.0 and min(ay, ax) >= 2.0 ** -1022:
            return atan2_tiny_normal_ratio(y, x)
        return _PY_ATAN2(y, x)
    return atan2_table_branch(y, x, table)
