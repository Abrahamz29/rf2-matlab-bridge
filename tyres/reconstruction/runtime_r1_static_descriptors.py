"""Bounded flat-ground descriptor inputs independent of a native snapshot."""

from __future__ import annotations

from dataclasses import dataclass
import math
import struct


CONSUMED_FLOAT_OFFSETS = (0x10, 0x14, 0x18, 0x1c, 0x20, 0x28)
SURFACE_OFFSET = 0x58
DEFAULT_RGBA_VA = 0x1416468B0


@dataclass(frozen=True)
class FlatGroundDescriptor:
    # Explicit tTool flat-ground scenario values. No TGM field is claimed.
    friction_scalars: tuple[float, float, float, float, float, float] = (
        1.0, 0.25, 0.5, 0.25, 0.75, 1.0)
    surface_index: int = 0

    def __post_init__(self):
        if (len(self.friction_scalars) != 6 or
                not all(math.isfinite(x) for x in self.friction_scalars) or
                not 0 <= self.surface_index < 7):
            raise ValueError('Six finite flat-ground factors and surface 0..6 required')


def consumed_terrain_bytes(descriptor: FlatGroundDescriptor) -> bytes:
    """Construct only the 989870/reader-consumed fields of a 0x5c extent."""
    result = bytearray(0x5c)
    for offset, value in zip(CONSUMED_FLOAT_OFFSETS,
                             descriptor.friction_scalars):
        struct.pack_into('<f', result, offset, value)
    struct.pack_into('<i', result, SURFACE_OFFSET, descriptor.surface_index)
    return bytes(result)


def default_rgba_from_runtime_initializer() -> bytes:
    """7dc350.c:879 writes 0x63000000 to DAT_1416468b0 on startup."""
    return struct.pack('<I', 0x63000000)
