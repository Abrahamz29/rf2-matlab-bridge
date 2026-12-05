"""Versioned QSA fixed-force defaults from ModMode9ac190 constructor.

This module leaves the active Case0..6 solver's hashed setup untouched.
Only the absent-key path is proven for the current Sport225 TGM/build.
"""
from __future__ import annotations

import math
import struct

from .tgm_input import strict_numbers

CONSTRUCTOR_DEFAULT_N = struct.unpack('<d', bytes.fromhex('000000000088a340'))[0]


def patch_test_forces_v2(model) -> tuple[float, float]:
    qsa = [section for section in model.sections
           if section.name == 'QuasiStaticAnalysis']
    if len(qsa) != 1:
        raise ValueError('Exactly one QuasiStaticAnalysis section required')
    result = []
    for key in ('LateralTestForce', 'LongitudinalTestForce'):
        fields = [field for field in qsa[0].assignments if field.key == key]
        if len(fields) > 1:
            raise ValueError(f'Duplicate {key}')
        if fields:
            values = strict_numbers(fields[0].raw_value)
            if len(values) != 1 or not math.isfinite(values[0]) or values[0] < 0:
                raise ValueError(f'One finite nonnegative {key} required')
            result.append(values[0])
        else:
            result.append(CONSTRUCTOR_DEFAULT_N)
    return tuple(result)
