"""Bounded 9ae430 initial thermal-grid writes from source material fields.

This constructs the state before the initializer's own eight 98d510 calls.
Those later calls and the first runtime step are separate boundaries.
The caller supplies the native initializer's temperature argument in Kelvin.
"""

import math

from .runtime_source_thermal import FLT_MIN


def initial_thermal_grid(source_thermal, initial_temperature_k):
    """Return 72 x 9 initial cells in native angular, material order.

    Source: retained ModMode 0x1409ae430.c:1727-1765. Only the initial writes
    to state offsets 0x00..0x58 are reconstructed; post-return state and
    contact history are separate.
    """
    temperature = float(initial_temperature_k)
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError('Finite positive initial Kelvin temperature required')
    materials = source_thermal['materials']
    if len(materials) != 9 or [row['index'] for row in materials] != list(range(9)):
        raise ValueError('Nine ordered source thermal materials required')
    prepared = []
    for row in materials:
        fields = row['fields']
        required = ('0x68', '0x180', '0x188', '0x190', '0x198')
        if any(key not in fields or not math.isfinite(fields[key]) for key in required):
            raise ValueError('Finite source thickness and depth coefficients required')
        thickness = fields['0x68']
        if thickness <= 0:
            raise ValueError('Positive initial remaining thickness required')
        reciprocal = 1.0 / (thickness + FLT_MIN)
        coefficients = (
            min(23.4375, reciprocal * fields['0x180']),
            min(23.4375, reciprocal * reciprocal * fields['0x188']),
            min(23.4375, reciprocal * reciprocal * fields['0x190']),
            min(23.4375, reciprocal * fields['0x198']),
        )
        prepared.append((thickness, reciprocal, coefficients))
    return [dict(angular_cell=angular, material_index=material,
                 temperatures=(temperature,) * 5, remaining_time_28=0.0,
                 thickness_30=prepared[material][0],
                 reciprocal_38=prepared[material][1],
                 coefficients_40_58=prepared[material][2])
            for angular in range(72) for material in range(9)]
