"""Prepared 98f150 df8 segments from an explicit predicted ring frame.

The caller must supply the seven current Runtime52 float32 profiles, the
predicted e10 frame, 72 native angle-table pairs, Runtime710, fifth argument,
and the e00 permutation from the *same* invocation. This is not a TGM-only
predictor and does not build or traverse the aab010 BVH.

Source: retained ModMode 0x14098f150 ASM, 98f47f..9900a2.
"""
import math
import struct


PROFILE_COUNT = 7
ANGLE_COUNT = 72
SEGMENT_COUNT = PROFILE_COUNT * ANGLE_COUNT


def _f32(value):
    """Make the native CVTPS2PD boundary explicit for supplied profile values."""
    try:
        result = struct.unpack('<f', struct.pack('<f', value))[0]
    except (OverflowError, struct.error, TypeError) as exc:
        raise ValueError('Finite float32 profile required') from exc
    if not math.isfinite(result):
        raise ValueError('Finite float32 profile required')
    return result


def _vec3(values, name):
    if len(values) != 3 or not all(math.isfinite(v) for v in values):
        raise ValueError(f'Finite {name} xyz required')
    return tuple(values)


def produce_segments(profiles, position, orientation, angle_pairs, depth, extension,
                     sample_to_segment):
    """Return 504 (start_xyz, end_xyz) records in native df8 slot order.

    `orientation` is the predicted ring's row-major 3x3 matrix. Column 0 is
    axial, columns 1/2 span the circumferential angle table. `angle_pairs`
    contains the native table's two binary64 values for each of 72 angles.
    `depth` is runtime+710 and `extension` is 98f150's fifth binary64 arg;
    their physical interpretations are deliberately left to upstream work.
    """
    if len(profiles) != PROFILE_COUNT or any(len(p) != 4 for p in profiles):
        raise ValueError('Seven (x,r,nx,nr) profiles required')
    if len(orientation) != 9 or not all(math.isfinite(v) for v in orientation):
        raise ValueError('Finite row-major 3x3 orientation required')
    position = _vec3(position, 'ring position')
    if len(angle_pairs) != ANGLE_COUNT or any(len(p) != 2 or not all(math.isfinite(v) for v in p)
                                              for p in angle_pairs):
        raise ValueError('72 finite native angle pairs required')
    if not math.isfinite(depth) or not math.isfinite(extension):
        raise ValueError('Finite depth and extension required')
    if (len(sample_to_segment) != SEGMENT_COUNT or
            any(type(v) is not int for v in sample_to_segment) or
            set(sample_to_segment) != set(range(SEGMENT_COUNT))):
        raise ValueError('Complete e00 uint16 permutation required')

    # 98f4a6..bd; separate operations preserve the SSE2 multiply/add order.
    scale = (extension * extension) * 1e-7 + 1.033
    if not math.isfinite(scale):
        raise ValueError('Finite segment scale required')
    axial = (orientation[0], orientation[3], orientation[6])
    radial_a = (orientation[1], orientation[4], orientation[7])
    radial_b = (orientation[2], orientation[5], orientation[8])
    profile_values = []
    for raw in profiles:
        x, r, nx, nr = (_f32(v) for v in raw)
        # 98f4c6 onward: native widens each float before binary64 arithmetic.
        profile_values.append((x - nx * depth, r - nr * depth, x * scale, r * scale))

    output = [None] * SEGMENT_COUNT
    for angle, (a, b) in enumerate(angle_pairs):
        # 98fc4b..98ffdf: each angular direction is formed once and reused.
        radial = tuple(a * radial_a[k] + b * radial_b[k] for k in range(3))
        for profile, (xs, rs, xe, re) in enumerate(profile_values):
            index = sample_to_segment[angle * PROFILE_COUNT + profile]
            start = tuple((xs * axial[k] + position[k]) + radial[k] * rs for k in range(3))
            end = tuple((xe * axial[k] + position[k]) + radial[k] * re for k in range(3))
            if profile == 6:
                # 98fc32 first forms XMM12 = center_z + xe*axis_z. At 990481
                # the radial product is added to that *completed* base.
                # The decompiler's unparenthesized expression can misleadingly
                # suggest (radial*re + center_z) + xe*axis_z.
                end = (end[0], radial[1] * re + (xe * axial[1] + position[1]),
                       radial[2] * re + (position[2] + xe * axial[2]))
            output[index] = (start, end)
    if any(row is None or not all(math.isfinite(v) for xyz in row for v in xyz)
           for row in output):
        raise ValueError('Nonfinite or unfilled segment')
    return tuple(output)
