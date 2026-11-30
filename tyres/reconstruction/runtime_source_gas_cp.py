"""Prepare the explicit TGM gas heat-capacity samples for runtime gas replay.

Only the sampled axis and values are source-derived here. Runtime extrapolation
policy and gas-factor construction are separate native inputs.
"""

from __future__ import annotations

import math

from .tgm_input import strict_numbers


KEY = 'InternalGasSpecificHeatAtConstantVolume'


def source_gas_cp_records(model):
    """Return native-shaped (temperature, inverse-next-step) and Cp records."""
    model.require_valid()
    assignments = [assignment for section in model.sections
                   for assignment in section.assignments if assignment.key == KEY]
    if len(assignments) < 2:
        raise ValueError(f'At least two explicit {KEY} samples required')
    pairs = tuple(strict_numbers(assignment.raw_value, 2)
                  for assignment in assignments)
    if any(temperature <= 0 or cp <= 0 for temperature, cp in pairs):
        raise ValueError('Positive Kelvin temperatures and gas Cp required')
    if any(a[0] >= b[0] for a, b in zip(pairs, pairs[1:])):
        raise ValueError('Strictly increasing gas Cp temperatures required')
    axis = tuple((temperature,
                  1.0 / (pairs[i + 1][0] - temperature) if i + 1 < len(pairs) else 0.0)
                 for i, (temperature, _) in enumerate(pairs))
    values = tuple(cp for _, cp in pairs)
    if not all(math.isfinite(x) for row in axis for x in row):
        raise ValueError('Finite prepared gas Cp axis required')
    return {'axis': axis, 'values': values,
            'source_lines': tuple(assignment.line for assignment in assignments)}
