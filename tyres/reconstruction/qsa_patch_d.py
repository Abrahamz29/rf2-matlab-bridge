"""Reconstruction of the current ModMode PatchV1 D producer.

Inputs are the ten native contact-test node records for one case. A captured
Sport225 case-0 replay matches all 7,644 working D float32 values bitwise.
This does not generate the source records from TGM geometry.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class PatchDNodeTrace:
    dense_x: tuple[float, ...]
    dense_y: tuple[float, ...]
    initial_depths: tuple[float, ...]
    final_depths: tuple[float, ...]


def _bracket(x: Sequence[float], target: float) -> int:
    """Return upper index with the native strict-less-than boundary rule."""
    for upper in range(1, 37):
        if target < x[upper]:
            return upper
    return 36


def _linear(x: Sequence[float], y: Sequence[float], target: float) -> float:
    upper = _bracket(x, target)
    lower = upper - 1
    return ((target - x[lower]) / (x[upper] - x[lower])) * (y[upper] - y[lower]) + y[lower]


def _float32(value: float) -> float:
    return struct.unpack('<f', struct.pack('<f', value))[0]


def patch_d_node(
    tests: Sequence[tuple[float, float]], step: float
) -> PatchDNodeTrace:
    """Reconstruct one node's twelve D values from ten (x,y) observations.

    Each pair corresponds to doubles at native node-record offsets +0 and
    +0x18.  ``step`` is the native state double at +0x3f0, in metres.
    """
    if len(tests) != 10 or not math.isfinite(step) or step <= 0:
        raise ValueError('Ten finite node pairs and positive finite step required')
    if any(len(pair) != 2 or not all(map(math.isfinite, pair)) for pair in tests):
        raise ValueError('Ten finite node pairs required')

    x = [0.0] * 37
    y = [0.0] * 37
    for i, (xi, yi) in enumerate(tests):
        x[4 * i] = float(xi)
        y[4 * i] = float(yi)
    for i in range(9):
        start = 4 * i
        dx = x[start + 4] - x[start]
        dy = y[start + 4] - y[start]
        for j, weight in enumerate((0.25, 0.5, 0.75), 1):
            x[start + j] = dx * weight + x[start]
            y[start + j] = dy * weight + y[start]

    # Native adjusts only the two inner depths around each sampled anchor.
    for center in range(8, 36, 4):
        if y[center - 4] > 0.0 and y[center] > 0.0:
            if x[center - 8] < x[center] and x[center - 4] < x[center + 4]:
                left_slope = (y[center] - y[center - 8]) / (x[center] - x[center - 8])
                right_slope = (y[center + 4] - y[center - 4]) / (x[center + 4] - x[center - 4])
                for offset, right_weight, left_weight in (
                    (-3, 0.0625, 0.5625),
                    (-2, 0.25, 0.25),
                    (-1, 0.5625, 0.0625),
                ):
                    idx = center + offset
                    old = y[idx]
                    y[idx] = (
                        (((x[idx] - x[center]) * right_slope + y[center]) - old) * right_weight
                        + (((x[idx] - x[center - 4]) * left_slope + y[center - 4]) - old) * left_weight
                        + old
                    )

    if any(x[i] <= x[i - 1] for i in range(1, 37)):
        raise ValueError('Native interpolation requires increasing x samples')
    depths = [_linear(x, y, i * step) for i in range(12)]
    depths[0] = min(depths[0], 0.0)
    initial = tuple(depths)
    for _ in range(10):
        for i in range(12):
            low = max(float(i) - 0.5, 0.0)
            high = min(float(i) + 0.5, 11.0)
            residual = 0.0
            for j in range(7):
                position = float(j) * (high * step - low * step) * (1.0 / 6.0) + low * step
                scaled = (1.0 / step) * position
                lower = min(int(scaled), 10)
                smooth = (depths[lower + 1] - depths[lower]) * (scaled - float(lower)) + depths[lower]
                residual = residual + (smooth - _linear(x, y, position))
            depths[i] = depths[i] - residual * 0.25 * (1.0 / 7.0)
            # Ghidra's clamp at 99f260.c:1475-1482 addresses local_978,
            # the first depth, even after a later depth was just updated.
            depths[0] = min(depths[0], 0.0)
    return PatchDNodeTrace(tuple(x), tuple(y), initial, tuple(depths))


def patch_d_material(
    tests: Sequence[Sequence[tuple[float, float]]], step: float
) -> tuple[float, ...]:
    """Return deflection-major 12×13 float32 D payload for one material."""
    if len(tests) != 10 or any(len(record) != 13 for record in tests):
        raise ValueError('Expected ten records with thirteen nodes each')
    result = [0.0] * (12 * 13)
    for node in range(13):
        trace = patch_d_node([record[node] for record in tests], step)
        for depth, value in enumerate(trace.final_depths):
            result[depth * 13 + node] = _float32(value)
    return tuple(result)


def patch_d_case(
    materials: Sequence[Sequence[Sequence[tuple[float, float]]]], step: float
) -> tuple[float, ...]:
    """Concatenate material-major D blocks for one of the eleven patch cases."""
    if not materials:
        raise ValueError('At least one material profile required')
    return tuple(value for tests in materials for value in patch_d_material(tests, step))
