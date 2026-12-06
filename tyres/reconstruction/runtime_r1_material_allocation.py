"""Complete nine-material R1 runtime allocation from source TGM."""

from __future__ import annotations

import struct

from .runtime_r1_material_headers import material_header_fields
from .runtime_r1_patch_material_tables import material_tables, read_d_cases
from .runtime_r1_patch_sidewalls import sidewall_tables


MATERIAL_STRIDE = 0x1cf8
MATERIAL_COUNT = 9
PATCH_OFFSET = 0x228


def build_material_allocation(model, tgm_path, *, patch_cases=None) -> bytes:
    """Produce all 9×0x1cf8 bytes without captured native material input."""
    headers = material_header_fields(model)
    if patch_cases is None:
        patch_cases = read_d_cases(tgm_path, len(model.nodes))
    tread = material_tables(model, tgm_path, patch_cases=patch_cases)
    sides = sidewall_tables(model, tgm_path, patch_cases=patch_cases)
    tables = (sides[0], *tread, sides[1])
    if len(headers) != MATERIAL_COUNT or len(tables) != MATERIAL_COUNT:
        raise ValueError('Nine headers and nine D tables required')
    result = bytearray(MATERIAL_COUNT * MATERIAL_STRIDE)
    for index, fields in enumerate(headers):
        if set(fields) != set(range(0, PATCH_OFFSET, 8)):
            raise ValueError('Every material-header double must be produced')
        at = index * MATERIAL_STRIDE
        for offset, value in fields.items():
            struct.pack_into('<d', result, at + offset, value)
        struct.pack_into('<1716f', result, at + PATCH_OFFSET, *tables[index])
    return bytes(result)
