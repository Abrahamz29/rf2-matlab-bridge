"""ModMode 1.103 PatchV1 D seven-to-thirteen load compatibility.

This is the on-load expansion in retained ModMode 0x1409a6550. It operates
on float32 words, one seven-value row per profile-node/depth pair. The current
writer emits the expanded thirteen-value rows; no native 13-to-7 export is
implied by this module.
"""

from __future__ import annotations

import struct
from typing import Sequence


def _f32(value: float) -> float:
    return struct.unpack('<f', struct.pack('<f', value))[0]


def expand_row(source: Sequence[float]) -> tuple[float, ...]:
    """Expand s0..s6 to three extrapolated endpoints on each side."""
    if len(source) != 7:
        raise ValueError('Expected seven float32 source values')
    s = tuple(_f32(value) for value in source)
    left = _f32(_f32(2.0 * s[0]) - s[1])
    right = _f32(_f32(2.0 * s[6]) - s[5])
    return (left, left, left, *s, right, right, right)


def expand_payload(payload: bytes, *, nodes: int, depths: int = 12) -> bytes:
    """Expand each stored 7-float row to the native 13-float working row.

    The loader walks rows backwards to grow its existing vector in place.
    This pure implementation emits the same destination order without an
    in-place overlap requirement.
    """
    if not isinstance(nodes, int) or nodes < 1 or depths != 12:
        raise ValueError('Explicit positive node count and twelve depths required')
    if len(payload) != nodes * depths * 7 * 4:
        raise ValueError('Legacy PatchV1 D byte length does not match shape')
    result = bytearray(nodes * depths * 13 * 4)
    for row in range(nodes * depths):
        source = struct.unpack_from('<7f', payload, row * 7 * 4)
        struct.pack_into('<13f', result, row * 13 * 4, *expand_row(source))
    return bytes(result)
