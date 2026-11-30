"""Bounded post-aac590 terrain grid correction from the retained caller ASM.

The native ``14008f5b0`` helper is intentionally an input boundary here: its
low binary32 return lanes must be observed or independently reconstructed.
This module implements only the caller's 49-slot arithmetic at 9906f0..765.
"""

from __future__ import annotations

import math
import struct
from typing import Mapping, Sequence


GridPoint = tuple[float, float, float]


def _f32(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("Finite binary32 operand required")
    try:
        rounded = struct.unpack("<f", struct.pack("<f", value))[0]
    except OverflowError as error:
        raise ValueError("Binary32 operand overflow") from error
    if not math.isfinite(rounded):
        raise ValueError("Finite binary32 result required")
    return rounded


def helper_arguments(
    points: Sequence[GridPoint], material_ids: Sequence[int | None],
    frequency_by_id: Mapping[int, float], *, pi_binary64: float,
) -> tuple[tuple[tuple[float, float], tuple[float, float]] | None, ...]:
    """Build the two XMM1/XMM2 low-double pairs passed to ``14008f5b0``.

    The second frequency is rounded after ``frequency * pi`` and before each
    multiplication by X or Z. XMM0 at the first call is not established by
    this caller and is therefore not fabricated here.
    """
    if len(points) != 49 or len(material_ids) != 49:
        raise ValueError("Exactly 49 grid points and material IDs required")
    if not math.isfinite(pi_binary64):
        raise ValueError("Finite captured pi constant required")
    result = []
    for point, material_id in zip(points, material_ids):
        if len(point) != 3 or not all(math.isfinite(v) for v in point):
            raise ValueError("Finite XYZ grid point required")
        if material_id is None:
            result.append(None)
            continue
        if material_id not in frequency_by_id or not 0 <= material_id <= 255:
            raise ValueError("Captured material frequency required")
        frequency = frequency_by_id[material_id]
        if not math.isfinite(frequency):
            raise ValueError("Finite material frequency required")
        x, _, z = point
        second_frequency = frequency * pi_binary64
        pairs = ((frequency * x, frequency * z),
                 (second_frequency * x, second_frequency * z))
        if not all(math.isfinite(value) for pair in pairs for value in pair):
            raise ValueError("Finite helper arguments required")
        result.append(pairs)
    return tuple(result)


def correct_grid_heights(
    points: Sequence[GridPoint], material_ids: Sequence[int | None],
    amplitude_by_id: Mapping[int, float],
    helper_low_f32: Sequence[tuple[float, float] | None], *, k_binary32: float,
) -> tuple[GridPoint, ...]:
    """Apply MULSS, ADDSS, MULSS, CVTSS2SD, ADDSD in caller order.

    ``helper_low_f32`` supplies the first and second XMM0 low lanes for every
    nonnull pointer. A null pointer bypasses the helper and leaves XYZ bytes
    conceptually untouched; the supplied tuple is rejected in that slot.
    """
    if len(points) != 49 or len(material_ids) != 49 or len(helper_low_f32) != 49:
        raise ValueError("Exactly 49 points, material IDs and helper pairs required")
    k = _f32(k_binary32)
    corrected = []
    for point, material_id, pair in zip(points, material_ids, helper_low_f32):
        if len(point) != 3 or not all(math.isfinite(v) for v in point):
            raise ValueError("Finite XYZ grid point required")
        if material_id is None:
            if pair is not None:
                raise ValueError("Null pointer cannot have helper returns")
            corrected.append(tuple(point))
            continue
        if not 0 <= material_id <= 255 or material_id not in amplitude_by_id:
            raise ValueError("Captured material amplitude required")
        if pair is None or len(pair) != 2:
            raise ValueError("Two helper return lanes required")
        amplitude = _f32(amplitude_by_id[material_id])
        first, second = (_f32(pair[0]), _f32(pair[1]))
        scaled_second = _f32(second * k)
        combined = _f32(scaled_second + first)
        displacement = _f32(combined * amplitude)
        x, y, z = point
        corrected.append((x, y + float(displacement), z))
    return tuple(corrected)
