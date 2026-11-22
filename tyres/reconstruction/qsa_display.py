"""tTool controller display expansion, separate from QSA integration.

Source: ModMode 7dc350 calls 9a4850(QSA,0,0) every eighth symmetric
controller update and immediately restores the symmetry flag. No forces,
contact history or bulk rotations are refreshed by that call.
"""
from dataclasses import dataclass, replace
import math


@dataclass(frozen=True)
class DisplayUpdate:
    state: object
    counter: int
    expanded: bool


def update_axisymmetric_display(state, *, symmetric, counter, profile_count,
                                layer_count, section_count):
    """Apply one controller update, not one solver iteration.

    The supplied counter is the controller's independent 32-bit counter.
    Python libm trig is used; native CRT bit identity is not asserted.
    """
    if type(counter) is not int or not 0 <= counter <= 0xffffffff:
        raise ValueError('Unsigned 32-bit display counter required')
    dims = (profile_count, layer_count, section_count)
    if any(type(n) is not int or n < 1 for n in dims):
        raise ValueError('Positive integer mesh dimensions required')
    count = profile_count * layer_count * section_count
    for values in (state.positions, state.velocities):
        if len(values) != count or any(len(v) != 3 or not all(map(math.isfinite, v)) for v in values):
            raise ValueError('Finite full-allocation positions and velocities required')
    if not symmetric:
        return DisplayUpdate(state, counter, False)
    counter = (counter + 1) & 0xffffffff
    if counter & 7:
        return DisplayUpdate(state, counter, False)
    active = profile_count * layer_count
    positions, velocities = list(state.positions), list(state.velocities)
    for sector in range(1, section_count):
        angle = (float(sector) * 6.283185307179586) / float(section_count)
        sine, cosine = math.sin(angle), math.cos(angle)
        for i in range(active):
            for source, target in ((state.positions, positions), (state.velocities, velocities)):
                x, y, z = source[i]
                target[sector * active + i] = (x, y * cosine - z * sine,
                                                z * cosine + y * sine)
    return DisplayUpdate(replace(state, positions=tuple(positions), velocities=tuple(velocities)), counter, True)
