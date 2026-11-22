"""Instruction-ordered 14098d510 binary32 convection power approximation.

Admitted environment: round-to-nearest-even MXCSR, gradual underflow (no
FTZ/DAZ), finite nonnegative base and finite exponent. This is an approximation
from retained assembly, not math.pow and not a native parity claim.
"""
from dataclasses import dataclass
import math
import struct


def _word(value):
    return struct.unpack('<I', struct.pack('<f', value))[0]


def _float(word):
    return struct.unpack('<f', struct.pack('<I', word))[0]


def _f32(value):
    try:
        value = struct.unpack('<f', struct.pack('<f', value))[0]
    except OverflowError:
        raise ValueError('Binary32 overflow outside admitted sector-pow domain') from None
    if not math.isfinite(value):
        raise ValueError('Finite binary32 stages required')
    return value


LOG_WORDS = (0x3d74552f, 0x3eee7397, 0x3fbd96dd, 0x402153f6, 0x4038d96c)
EXP_WORDS = (0x3d9fcb52, 0x3e677e26, 0x3f322226, 0x3f7ffb19)
LOWER_WORD = 0xc2fdffff


@dataclass(frozen=True)
class SectorPowerResult:
    base_float32: float
    exponent_float32: float
    mantissa: float
    binary_exponent: int
    logarithm: float
    unclamped_coordinate: float
    coordinate: float
    integer_exponent: int
    fraction: float
    scale_word: int
    value: float


def sector_power(base, exponent, *, rounding='nearest_even'):
    """Return traced native approximation after the caller's double base multiply.

Zero/subnormal bases deliberately follow native bit decomposition, without a
mathematical zero-power special case. Negative bases and exponent-scale overflow
are excluded. Other MXCSR rounding modes and FTZ/DAZ are not emulated.
    """
    if rounding != 'nearest_even':
        raise ValueError('Only nearest-even MXCSR is implemented')
    if not math.isfinite(base) or base < 0 or not math.isfinite(exponent):
        raise ValueError('Finite nonnegative base and finite exponent required')
    b, power = _f32(base), _f32(exponent)
    bits = _word(b)
    mantissa = _float((bits & 0x7fffff) | 0x3f800000)
    binary_exponent = ((bits >> 23) & 255) - 127
    a, c1, c2, c3, c4 = map(_float, LOG_WORDS)
    p = _f32(mantissa*a)
    p = _f32(p-c1)
    p = _f32(p*mantissa)
    p = _f32(p+c2)
    p = _f32(p*mantissa)
    p = _f32(p-c3)
    p = _f32(p*mantissa)
    p = _f32(p+c4)
    p = _f32(p*_f32(mantissa-1.0))
    logarithm = _f32(p+float(binary_exponent))
    raw = _f32(power*logarithm)
    coordinate = max(_float(LOWER_WORD), raw)
    integer = round(_f32(coordinate-0.5))  # CVTSS2SI under nearest-even
    if not -127 <= integer <= 127:
        raise ValueError('Native scale outside admitted finite exponent range')
    fraction = _f32(coordinate-_f32(float(integer)))
    a, c1, c2, c3 = map(_float, EXP_WORDS)
    p = _f32(fraction*a)
    p = _f32(p+c1)
    p = _f32(p*fraction)
    p = _f32(p+c2)
    p = _f32(p*fraction)
    p = _f32(p+c3)
    scale_word = (integer+127) << 23
    value = _f32(p*_float(scale_word))
    return SectorPowerResult(b, power, mantissa, binary_exponent, logarithm,
                             raw, coordinate, integer, fraction, scale_word, value)
