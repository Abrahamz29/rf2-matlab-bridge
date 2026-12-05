"""9ae430 constructor damping from initial lookup diagonal and TGM ratios."""
import math
import struct


def initial_ring_damping(runtime52, *, mass, principal_inertia, damping_ratios):
    """Six dampers: native 9b2f52..9b3067 multiplication/square-root order.

    Lookup indices 12,14,14 select translational diagonal stiffness;
    indices 19,22,22 select rotational diagonal stiffness. This constructor
    stage is not recomputed from every later running lookup.
    """
    if len(runtime52) != 52 or len(principal_inertia) != 3 or len(damping_ratios) != 6:
        raise ValueError('52 lookup floats, three inertias and six damping ratios required')
    if not all(map(math.isfinite, (*runtime52, mass, *principal_inertia, *damping_ratios))):
        raise ValueError('Finite constructor inputs required')
    if mass <= 0 or any(v <= 0 for v in principal_inertia):
        raise ValueError('Positive ring mass and principal inertias required')
    if any(struct.unpack('<f', struct.pack('<f', v))[0] != v for v in runtime52):
        raise ValueError('Initial lookup values must already be binary32')
    if any(runtime52[i] < 0 for i in (12, 14, 19, 22)):
        raise ValueError('Nonnegative selected diagonal stiffness required')
    twice_root_mass = math.sqrt(mass) * 2.0
    translations = tuple(damping_ratios[i] *
                         (twice_root_mass * math.sqrt(runtime52[j]))
                         for i, j in enumerate((12, 14, 14)))
    rotations = tuple(damping_ratios[i + 3] *
                      (math.sqrt(runtime52[j] * principal_inertia[i]) * 2.0)
                      for i, j in enumerate((19, 22, 22)))
    return translations + rotations
