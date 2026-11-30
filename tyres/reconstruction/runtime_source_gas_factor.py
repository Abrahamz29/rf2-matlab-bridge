"""Source producer for runtime gas factor at offset 0x1268.

The initializer stores the reciprocal of the source descriptor's
InternalGasMolarMass. The constructor supplies a binary64 default if the TGM
omits that key. This does not produce the runtime gas state or volume lookup.
"""

from __future__ import annotations

import math
import struct

from .tgm_input import strict_numbers


KEY = 'InternalGasMolarMass'
DEFAULT_MOLAR_MASS_BITS = 0x3F9DAA4FCA42AED1
DEFAULT_MOLAR_MASS = struct.unpack('<d', struct.pack('<Q', DEFAULT_MOLAR_MASS_BITS))[0]


def source_gas_factor(model):
    """Return the TGM/constructor molar mass and native reciprocal factor."""
    model.require_valid()
    assignments = [assignment for section in model.sections
                   if section.name == 'Realtime'
                   for assignment in section.assignments if assignment.key == KEY]
    if len(assignments) > 1:
        raise ValueError(f'Expected at most one {KEY} assignment')
    if assignments:
        assignment = assignments[0]
        raw = assignment.raw_value.strip()
        molar_mass = strict_numbers(raw, 1)[0] if raw.startswith('(') else strict_numbers(raw)[0]
        origin = 'tgm_override'
        line = assignment.line
    else:
        molar_mass = DEFAULT_MOLAR_MASS
        origin = 'constructor_default'
        line = None
    if not math.isfinite(molar_mass) or molar_mass <= 0:
        raise ValueError(f'{KEY} must be finite and positive')
    factor = 1.0 / molar_mass
    if not math.isfinite(factor):
        raise ValueError('Runtime gas factor must be finite')
    return {'molar_mass': molar_mass, 'factor_1268': factor,
            'origin': origin, 'source_line': line}
