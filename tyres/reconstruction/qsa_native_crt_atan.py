"""Bounded reconstruction of ModMode's CRT atan2 numerical return paths.

The finite table, small-ratio and finite underflow branches follow the retained
local 0x14055df6c decompilation. NaN handling and floating-point status flags
are not modeled; native standalone return parity is untested.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
import os
from pathlib import Path
import struct

EXE_SHA256 = "0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460"
# The capture in references/rf2-reconstruction/modmode-runtime-capture.json
# replaces .text only. Both lookup tables belong to the unchanged .rdata.
_ANALYSIS_PE_SHA256 = "f691415989272ff52276cfda631dd4cb81d723d6a6d6c3abac9768f8c95f55fa"
_TABLE_BYTES_SHA256 = "bd7c7b7c75c022bf3f432ece973c525c780ec62b57fe583713b7adcdbf7cc674"
IMAGE_BASE = 0x140000000
TABLE_HIGH_VA = 0x140eef8c0
TABLE_LOW_VA = 0x140ef0050
TABLE_COUNT = 241
_PY_ATAN2 = math.atan2


@dataclass(frozen=True)
class AtanTable:
    high: tuple[float, ...]
    low: tuple[float, ...]
    pe_sha256: str


def _va_to_offset(data: bytes, va: int) -> int:
    header = struct.unpack_from("<I", data, 0x3c)[0]
    count = struct.unpack_from("<H", data, header + 6)[0]
    optional_size = struct.unpack_from("<H", data, header + 20)[0]
    section_start = header + 24 + optional_size
    rva = va - IMAGE_BASE
    for index in range(count):
        entry = section_start + 40 * index
        section_rva = struct.unpack_from("<I", data, entry + 12)[0]
        raw_size, raw_start = struct.unpack_from("<II", data, entry + 16)
        if section_rva <= rva < section_rva + raw_size:
            return raw_start + rva - section_rva
    raise ValueError(f"VA {va:#x} outside PE raw sections")


def load_atan_table(pe_path: Path) -> AtanTable:
    data = Path(pe_path).read_bytes()
    if hashlib.sha256(data).hexdigest() != EXE_SHA256:
        raise ValueError("Installed ModMode PE hash differs from measured build")
    return _decode_atan_table(data)


def load_patch_atan_table(pe_path: Path) -> AtanTable:
    """Use the verified installed PE or an explicitly selected read-only archive."""
    archive = os.environ.get("RF2_QSA_ATAN_ARCHIVE")
    if not archive:
        return load_atan_table(pe_path)
    data = Path(archive).read_bytes()
    if hashlib.sha256(data).hexdigest() != _ANALYSIS_PE_SHA256:
        raise ValueError("Archived ModMode PE hash differs from the verified capture")
    return _decode_atan_table(data, archived=True)


def _decode_atan_table(data: bytes, *, archived=False) -> AtanTable:
    starts = (_va_to_offset(data, TABLE_HIGH_VA), _va_to_offset(data, TABLE_LOW_VA))
    if archived:
        tables = b"".join(data[start:start+8*TABLE_COUNT] for start in starts)
        if hashlib.sha256(tables).hexdigest() != _TABLE_BYTES_SHA256:
            raise ValueError("Archived CRT atan table digest differs")
    high, low = (struct.unpack_from(f"<{TABLE_COUNT}d", data, start) for start in starts)
    if not (high[0] == 0.06241878867149353 and
            high[-1] == 0.785398006439209 and
            all(math.isfinite(v) for v in (*high, *low))):
        raise ValueError("CRT atan table shape differs")
    return AtanTable(high, low, EXE_SHA256)


def _truncate_low_27_bits(value: float) -> float:
    bits = struct.unpack("<Q", struct.pack("<d", value))[0]
    return struct.unpack("<d", struct.pack("<Q", bits & 0xfffffffff8000000))[0]


def atan2_table_branch(y: float, x: float, table: AtanTable,
                       fallback=math.atan2) -> float:
    """Reproduce the observed finite table path; fallback elsewhere.

    The fallback is intentionally explicit because 0x14055df6c also has a
    distinct small-ratio polynomial and IEEE exceptional-value branches.
    """
    if not (math.isfinite(y) and math.isfinite(x)) or y == 0.0 or x == 0.0:
        return fallback(y, x)
    ay, ax = abs(y), abs(x)
    swapped = ax <= ay and ax != ay
    numerator, denominator = (ax, ay) if swapped else (ay, ax)
    ratio = numerator / denominator
    if ratio <= 0.0625 or not math.isfinite(ratio) or denominator < 2.0 ** -1022:
        return fallback(y, x)
    index = int(ratio * 256.0 + 0.5) - 16
    if not 0 <= index < TABLE_COUNT:
        raise ValueError("CRT atan table index outside allocation")
    t = (index + 16) * 0.00390625
    high, low = table.high[index], table.low[index]
    exponent = math.frexp(denominator)[1] - 1
    scale = -exponent
    first_scale = int(scale / 2)  # C integer division truncates toward zero.
    a = math.ldexp(math.ldexp(numerator, first_scale), scale - first_scale)
    b = math.ldexp(math.ldexp(denominator, first_scale), scale - first_scale)
    b_high = _truncate_low_27_bits(b)
    correction = ((a - b_high * t) - (b - b_high) * t) / (t * a + b)
    correction = ((correction + low) -
                  (0.33333333333224097 - correction * correction * 0.19999918038989142)
                  * correction * correction * correction)
    if swapped:
        high = 1.5707963267948966 - high
        correction = 6.123233995736766e-17 - correction
    if x < 0.0:
        high = 3.1415926218032837 - high
        correction = 3.178650954705639e-08 - correction
    result = high + correction
    return -result if y < 0.0 else result


def _truncate_low_32(value: float) -> float:
    bits = struct.unpack("<Q", struct.pack("<d", value))[0]
    return struct.unpack("<d", struct.pack("<Q", bits & 0xffffffff00000000))[0]


def atan2_small_ratio(y: float, x: float) -> float:
    """Decompiled polynomial path for normal finite ratio 1e-8..1/16."""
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
    """Decompiled direct-ratio path below 1e-8 for normal inputs."""
    if not (math.isfinite(y) and math.isfinite(x)) or y == 0.0 or x == 0.0:
        raise ValueError("Finite nonzero arguments required")
    ay, ax = abs(y), abs(x)
    swapped = ax < ay
    numerator, denominator = (ax, ay) if swapped else (ay, ax)
    ratio = numerator / denominator
    if not (0.0 < ratio < 1e-8 and numerator >= 2.0 ** -1022):
        raise ValueError("Outside bounded normal tiny-ratio branch")
    high = 0.0
    correction = ratio
    if swapped:
        high = 1.5707963267948966 - high
        correction = 6.123233995736766e-17 - correction
    if x < 0.0:
        high = 3.1415926218032837 - high
        correction = 3.178650954705639e-08 - correction
    result = high + correction
    return -result if y < 0.0 else result


def atan2_non_nan_corner(y: float, x: float) -> float | None:
    """Return signed-zero/axis/infinity values; reject the native NaN path."""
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


def _exponent_bits(value: float) -> int:
    return (struct.unpack("<Q", struct.pack("<d", value))[0] >> 52) & 0x7ff


def _rescale_both_small(y: float, x: float) -> tuple[float, float]:
    """Source exponent lift when both finite magnitudes have exponent <1021."""
    if _exponent_bits(y) >= 0x3fd or _exponent_bits(x) >= 0x3fd:
        return y, x

    def lift(value: float) -> float:
        bits = struct.unpack("<Q", struct.pack("<d", value))[0]
        if _exponent_bits(value) == 0:
            raised = struct.unpack("<d", struct.pack("<Q", bits | 0x4010000000000000))[0]
            return raised + 4.0 if bits >> 63 else raised - 4.0
        return struct.unpack("<d", struct.pack("<Q", bits + 0x4000000000000000))[0]

    return lift(y), lift(x)


def atan2_positive_x_underflow(y: float, x: float) -> float:
    """Source direct-ratio and rounded-subnormal result for tiny y/positive x.

    The exponent test is made after the native both-small rescaling. The
    returned numerical value excludes native `_set_statfp` side effects.
    """
    if not (math.isfinite(y) and math.isfinite(x) and y != 0.0 and x > 0.0):
        raise ValueError("Finite nonzero y and positive x required")
    raised_y, raised_x = _rescale_both_small(y, x)
    gap = _exponent_bits(raised_y) - _exponent_bits(raised_x)
    if gap >= -28:
        raise ValueError("Outside source positive-X direct-ratio branch")
    if gap < -0x432:
        return math.copysign(0.0, y)
    if gap > -0x3ff:
        return raised_y / raised_x

    scaled_ratio = (raised_y * 1.2676506002282294e30) / raised_x
    source_bits = struct.unpack("<Q", struct.pack("<d", scaled_ratio))[0]
    result_exponent = ((source_bits & 0x7fffffffffffffff) >> 52) - 100
    result_bits = 0
    if result_exponent < 1:
        if 1 - result_exponent < 0x37:
            result_bits = ((source_bits & 0x1fffffffffffff) |
                           0x10000000000000) >> (-result_exponent)
            result_bits = (result_bits >> 1) + (result_bits & 1)
    else:
        result_bits = (result_exponent << 52) | (source_bits & 0xfffffffffffff)
    result_bits |= source_bits & 0x8000000000000000
    return struct.unpack("<d", struct.pack("<Q", result_bits))[0]


def atan2_observed(y: float, x: float, table: AtanTable) -> float:
    """Compose source-reconstructed finite paths and bounded non-NaN corners.

    The retained Sport225 cases establish observer-output parity only, not
    standalone native return parity or floating-point status flags.
    """
    corner = atan2_non_nan_corner(y, x)
    if corner is not None:
        return corner
    original_y, original_x = y, x
    y, x = _rescale_both_small(y, x)
    exponent_gap = _exponent_bits(y) - _exponent_bits(x)
    if exponent_gap > 0x38:
        return math.copysign(1.5707963267948966, y)
    if exponent_gap < -0x1c and x > 0.0:
        return atan2_positive_x_underflow(original_y, original_x)
    if exponent_gap < -0x38 and x < 0.0:
        return math.copysign(math.pi, y)
    ay, ax = abs(y), abs(x)
    ratio = min(ay, ax) / max(ay, ax)
    if ratio <= 0.0625:
        if ratio >= 1e-8:
            return atan2_small_ratio(y, x)
        if ratio > 0.0:
            return atan2_tiny_normal_ratio(y, x)
        return _PY_ATAN2(y, x)
    return atan2_table_branch(y, x, table)
