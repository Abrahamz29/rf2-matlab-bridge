"""The 9ae430 initial 72 by 7 segment writer, before BVH ordering.

The input profile is the seven float32 Runtime52 node rows. The result is
source-sample order; aabd70 later reorders the records and writes e00/e08.
"""
from __future__ import annotations

import math
import struct

from .qsa_native_crt_trig import sin_cos


def initial_angle_pairs(two_pi: float, inverse_72: float) -> tuple:
    """9ae500: integer angle times native 2pi constant, then native 1/72."""
    if not math.isfinite(two_pi) or not math.isfinite(inverse_72) or two_pi <= 0 or inverse_72 <= 0:
        raise ValueError("Positive finite native angle constants required")
    return tuple(sin_cos((float(i) * two_pi) * inverse_72) for i in range(72))


def initial_segments(profiles, depth: float, angle_pairs) -> tuple:
    """9af3ed..9af965: exact native operation order for 504 six-double rows."""
    profiles = tuple(tuple(row) for row in profiles)
    angles = tuple(tuple(row) for row in angle_pairs)
    if (len(profiles) != 7 or any(len(row) != 4 for row in profiles) or
            len(angles) != 72 or any(len(row) != 2 for row in angles) or
            not math.isfinite(depth) or
            not all(math.isfinite(x) for row in (*profiles, *angles) for x in row)):
        raise ValueError("Seven finite profile4 rows, depth and 72 angle pairs required")
    if any(struct.unpack('<f', struct.pack('<f', x))[0] != x
           for row in profiles for x in row):
        raise ValueError("Profile rows must be stored float32 values")
    result = []
    for sine, cosine in angles:
        for x, radius, axial_normal, radial_normal in profiles:
            # 9ae430 stores start and end at 48-byte stride while e00 is still
            # identity. Keep the separate multiply/subtract order for last-bit
            # parity, including signed zero at the first angular sample.
            radial_sine = radius * sine
            radial_cosine = radius * cosine
            start = (x - axial_normal * depth,
                     radial_sine - radial_normal * sine * depth,
                     radial_cosine - radial_normal * cosine * depth)
            end = (x, radial_sine, radial_cosine)
            result.append((*start, *end))
    return tuple(result)
