"""Offline admission checks for the bounded first-thermal raw packet format."""
from __future__ import annotations

import struct
import unittest

from capture_r1_first_thermal_trajectory import (FIXED_SIZES, LABELS,
                                                 sha, validate_packet,
                                                 validate_sequence)


def packet() -> tuple[dict, bytes]:
    runtime = 0x140000000
    pool, left, right, grid, materials = (0x200000000, 0x210000000,
                                          0x220000000, 0x230000000, 0x240000000)
    active, axis, values = (0x250000000, 0x260000000, 0x270000000)
    sizes = (*FIXED_SIZES, 8, 32, 16)
    header = bytearray(FIXED_SIZES[0])
    for offset, value in ((0x708, pool), (0xd80, left), (0xd88, right),
                          (0xd98, grid), (0x1248, materials), (0xd70, active),
                          (0x1270, axis), (0x1278, axis + 32),
                          (0x1280, axis + 32), (0x1298, values),
                          (0x12a0, values + 16), (0x12a8, values + 16)):
        struct.pack_into('<Q', header, offset, value)
    struct.pack_into('<I', header, 0x700, 504)
    struct.pack_into('<I', header, 0xd68, 1)
    grid_raw = b''.join(struct.pack('<Q', left + c * 0x60 if m == 0 else
                                    right + c * 0x60 if m == 8 else
                                    pool + (c * 7 + m - 1) * 0x108)
                        for c in range(72) for m in range(9))
    chunks = [bytes(header), bytes(sizes[1]), bytes(sizes[2]), bytes(sizes[3]),
              grid_raw, bytes(sizes[5]), struct.pack('<Q', pool),
              bytes(sizes[7]), bytes(sizes[8])]
    raw = b''.join(chunks)
    addresses = (runtime, pool, left, right, grid, materials, active, axis,
                 values)
    ranges = []
    offset = 0
    for label, address, size in zip(LABELS, addresses, sizes):
        ranges.append(dict(label=label, address=hex(address), offset=offset,
                           size=size))
        offset += size
    meta = dict(kind='packet', runtime=hex(runtime), thread=123,
                sequence=0, phase='constructor_sector', edge='enter',
                total_bytes=len(raw), sha256=sha(raw), active_contacts=1,
                ranges=ranges)
    return meta, raw


class TestThermalCaptureValidation(unittest.TestCase):
    def test_exact_allocation_packet_and_corrupt_grid(self) -> None:
        meta, raw = packet()
        result = validate_packet(meta, raw, 0x140000000, 123, 0)
        self.assertEqual(result['active_contacts'], 1)
        damaged = bytearray(raw)
        damaged[meta['ranges'][4]['offset'] + 8] ^= 1
        meta = {**meta, 'sha256': sha(damaged)}
        with self.assertRaisesRegex(ValueError, 'grid membership'):
            validate_packet(meta, bytes(damaged), 0x140000000, 123, 0)

    def test_phase_order_and_missing_boundary(self) -> None:
        phases = [('constructor_sector', edge) for _ in range(8)
                  for edge in ('enter', 'leave')]
        phases += [('constructor', 'leave'), ('runtime', 'enter'),
                   ('runtime_collision', 'enter'), ('runtime_collision', 'leave'),
                   ('runtime_sector', 'enter'), ('runtime_sector', 'leave'),
                   ('runtime_contacts', 'enter'), ('runtime_contacts', 'leave'),
                   ('runtime_gas', 'enter'), ('runtime_gas', 'leave'),
                   ('runtime', 'leave')]
        completion = dict(constructor_sectors=8, runtime_sectors=1,
                          collision_calls=1, contact_calls=1, gas_calls=1)
        validate_sequence(phases, completion)
        with self.assertRaisesRegex(ValueError, 'Missing or unordered'):
            validate_sequence(phases[:-2] + phases[-1:], completion)


if __name__ == '__main__':
    unittest.main()
