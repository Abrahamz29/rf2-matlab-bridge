"""Bounded MSVC CRT atan2 table branch used by ModMode's QSA ring observer.

The finite ratio > 1/16 table path follows local 0x14055df6c decompilation.
Zero and smaller-ratio inputs currently use Python's atan2. This mixed helper
has measured *observer-output* parity for the retained Sport225 Case 0–2
states; it is not a complete CRT atan2 replacement for arbitrary arguments.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import struct

EXE_SHA256 = "0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460"
IMAGE_BASE = 0x140000000
TABLE_HIGH_VA = 0x140eef8c0
TABLE_LOW_VA = 0x140ef0050
TABLE_COUNT = 241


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
    sha = hashlib.sha256(data).hexdigest()
    if sha != EXE_SHA256:
        raise ValueError("Installed ModMode PE hash differs from measured build")
    starts = (_va_to_offset(data, TABLE_HIGH_VA), _va_to_offset(data, TABLE_LOW_VA))
    high, low = (struct.unpack_from(f"<{TABLE_COUNT}d", data, start) for start in starts)
    if not (high[0] == 0.06241878867149353 and
            high[-1] == 0.785398006439209 and
            all(math.isfinite(v) for v in (*high, *low))):
        raise ValueError("CRT atan table shape differs")
    return AtanTable(high, low, sha)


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
