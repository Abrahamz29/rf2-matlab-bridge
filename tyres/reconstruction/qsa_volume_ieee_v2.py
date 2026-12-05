"""Additive IEEE-754 variant of the native QSA volume-to-lookup blend.

This module intentionally leaves qsa_volume.py and its finite-input callers
untouched.  It follows the retained 0x14099f260 final lookup branch: a
positive MID constant, positive selected side constants, P/T/R additions,
then normalization by the blended constant.  The selected-axis 0/0 is an
IEEE division, not a missing value or a zero interpolation fraction.
"""
from __future__ import annotations

import math
import struct

from tyres.reconstruction.qsa_volume import VolumeCase


# Windows x64 SSE2 DIVSD 0/0 produces this negative quiet NaN in the observed
# one-point tTool branch. Preserve its bits as a value, including propagation.
_NEGATIVE_QNAN = struct.unpack('<d', bytes.fromhex('000000000000f8ff'))[0]


def _ieee_div(numerator: float, denominator: float) -> float:
    """IEEE double division for finite operands, including signed zero."""
    if denominator != 0.0:
        return numerator / denominator
    if numerator == 0.0:
        return _NEGATIVE_QNAN
    return math.copysign(math.inf, numerator) * math.copysign(1.0, denominator)


def lookup_volume_coefficients_ieee(cases, query, lookup_v0):
    """Return header8..11 using the native P/T/R case selection and IEEE division.

    `cases` are MID,Plo,Phi,Tlo,Thi,Rlo,Rhi. `query` uses the case's
    pressure, temperature and *rotation coordinate*, with no implicit squaring.
    `lookup_v0` is source-produced header8 in m^3; the caller owns its origin.
    Finite inputs are required, but the result may legitimately contain NaNs.
    """
    cases = tuple(cases)
    query = tuple(query)
    if len(cases) != 7 or len(query) != 3:
        raise ValueError('Seven cases and P/T/R query required')
    if any(not isinstance(c, VolumeCase) or len(c.coefficients) != 4
           for c in cases):
        raise ValueError('Four coefficients per VolumeCase required')
    values = (*query, lookup_v0,
              *(v for c in cases for v in
                (c.pressure, c.temperature, c.rotation, *c.coefficients)))
    if not all(isinstance(v, (int, float)) and math.isfinite(v)
               for v in values):
        raise ValueError('Finite numeric case inputs required')
    base = cases[0]
    coefficients = list(base.coefficients)
    steps = []
    if not base.coefficients[0] > 0.0:
        return {'header8_11': (lookup_v0, 0.0, 0.0, 0.0),
                'blended': None, 'normalization': None, 'steps': ()}
    for axis, name in enumerate(('pressure', 'temperature', 'rotation')):
        midpoint = getattr(base, name)
        selected = 1 + 2 * axis + int(midpoint <= query[axis])
        side = cases[selected]
        fraction = None
        if side.coefficients[0] > 0.0:
            fraction = _ieee_div(query[axis] - midpoint,
                                 getattr(side, name) - midpoint)
            coefficients = [current + (other - original) * fraction
                            for current, other, original in
                            zip(coefficients, side.coefficients,
                                base.coefficients)]
        steps.append({'axis': name, 'case_index': selected,
                      'fraction': fraction,
                      'coefficients': tuple(coefficients)})
    scale = _ieee_div(lookup_v0, coefficients[0])
    return {'header8_11':
                (lookup_v0, *(v * scale for v in coefficients[1:])),
            'blended': tuple(coefficients), 'normalization': scale,
            'steps': tuple(steps)}


__all__ = ['VolumeCase', 'lookup_volume_coefficients_ieee']
