"""989870 feedback consumed by the following patch, spring and gas updates."""
import math


def force_feedback(replay, *, orientation, initial_force):
    """Return f88 and 12d8/12e0/12e8/12f0 from generated bristle results.

    Normal-load diagnostics are accumulated before dispatcher/history gates.
    f88 counts accepted provisional histories. The two patch coordinates are
    projections of force increment on the ring's axial and third axes.
    """
    if len(orientation) != 9 or len(initial_force) != 3 or not all(
            math.isfinite(x) for x in (*orientation, *initial_force)):
        raise ValueError('Finite orientation and incoming force required')
    bristles = replay.get('replay', replay)
    load = damped_load = 0.0
    count = 0
    for row in bristles['contacts']:
        for bristle in row['result']['bristles']:
            stages = bristle['replay'].get('stages', {})
            normal = stages.get('normal')
            if normal is not None:
                load = normal['diagnostic_12d8'] + load
                damped_load = normal['diagnostic_12e0'] + damped_load
            history = stages.get('initial_history')
            if history is not None:
                count += int(history.increments_f88)
    x, y, z = (f - old for f, old in zip(bristles['force_before_tail'], initial_force))
    o = orientation
    axial = (y * o[3] + x * o[0]) + z * o[6]
    third = (x * o[2] + y * o[5]) + z * o[8]
    if not all(map(math.isfinite, (load, damped_load, axial, third))):
        raise ValueError('Finite generated force feedback required')
    return {'f88': count, '12d8': load, '12e0': damped_load,
            '12e8': axial, '12f0': third}
