"""Sparse R1 initial runtime controls for the bounded flat-scene engine."""

from __future__ import annotations

import struct


# Remaining unresolved constructor numeric lanes and administrative pointer
# bindings. All other first-16-step values are written from TGM, operating
# point, sector layout, ring, gas, or dynamic force state by the engine.
# This is a fixture-specific consumption map, not a general ABI definition.
REQUIRED_LANES = (
    0x708, 0x9a8, 0x9b0,
    0xd70, 0xdd8, 0xde0,
    0x11c0, 0x11c8, 0x11d0,
    0x1248,
)


def sector_cells(num_sections=72):
    if num_sections != 72:
        raise ValueError('This R1 sector layout is proven for 72 sections')
    return tuple(tuple((sector * 9 + j) % 72 for j in range(10))
                 for sector in range(8))


def initial_sector_weighted_temperature(material_weights, temperature_k):
    """The constructor's eight identical +0x50 weighted sums at uniform T."""
    if len(material_weights) != 9:
        raise ValueError('Nine TGM-derived material weights required')
    totals = []
    for _ in range(9):
        value = 0.0
        for _cell in range(9):
            value = value + temperature_k
        totals.append(value)
    weighted = totals[0] * material_weights[0]
    for m in range(1, 9):
        weighted = totals[m] * material_weights[m] + weighted
    return weighted


def neutral_header(control_lanes: dict[int, bytes], *, sections=72) -> bytes:
    """Create a zero-initialized header from explicit bounded controls.

    The caller must supply each required control lane with provenance. The
    native constructor packet is one possible oracle adapter, not an input
    requirement of this builder. Sector cell lists are generated here.
    """
    if set(control_lanes) != set(REQUIRED_LANES):
        raise ValueError('Complete explicit initial control lane map required')
    header = bytearray(0x1408)
    for offset, raw in control_lanes.items():
        if type(offset) is not int or type(raw) is not bytes or len(raw) != 8:
            raise ValueError('Each initial control lane must be eight bytes')
        header[offset:offset + 8] = raw
    for sector, cells in enumerate(sector_cells(sections)):
        struct.pack_into('<10H', header, 0x400 + sector * 0x60, *cells)
    return bytes(header)


def observed_control_lanes(header: bytes) -> dict[int, bytes]:
    """Narrow oracle adapter for unresolved initial values only."""
    if len(header) != 0x1408:
        raise ValueError('Full observed runtime header required')
    return {offset: header[offset:offset + 8] for offset in REQUIRED_LANES}
