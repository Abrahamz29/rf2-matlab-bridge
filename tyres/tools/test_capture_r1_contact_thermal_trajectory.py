"""Offline packet admission checks for the active-sector R1 recorder."""
from __future__ import annotations

import struct
import json
from pathlib import Path
import tempfile
import unittest

from capture_r1_contact_thermal_trajectory import (sha, validate_directory,
                                                   validate_packet)
from test_capture_r1_first_thermal_trajectory import packet as base_packet


def packet() -> tuple[dict, bytes]:
    meta, raw = base_packet()
    header = bytearray(raw[:0x1408])
    axis_addresses = (0x280000000, 0x290000000, 0x2a0000000)
    axis_counts = (5, 3, 4)
    for descriptor, address, count in zip((0x1130, 0x1158, 0x1180),
                                          axis_addresses, axis_counts):
        struct.pack_into('<3Q4f', header, descriptor, address,
                         address + count * 16, address + count * 16,
                         1., 0., 1., 1.)
    table_address = 0x2b0000000
    struct.pack_into('<I', header, 0x11a8, 7)
    struct.pack_into('<Q', header, 0x11b0, table_address)
    header[0x13d0] = 1
    header[0x13d1] = 1
    prefix = bytes(header) + raw[0x1408:]
    pieces = []
    ranges = list(meta['ranges'])
    offset = len(prefix)
    for name, address, count in zip(('volume_pressure_axis',
                                     'volume_temperature_axis',
                                     'volume_rotation_axis'),
                                    axis_addresses, axis_counts):
        samples = b''.join(struct.pack('<2d', float(i), 1.)
                           for i in range(count))
        ranges.append(dict(label=name, address=hex(address),
                           offset=offset, size=len(samples)))
        pieces.append(samples)
        offset += len(samples)
    table = bytes(60 * 208)
    ranges.append(dict(label='volume_table', address=hex(table_address),
                       offset=offset, size=len(table)))
    complete = prefix + b''.join(pieces) + table
    meta.update(ranges=ranges, total_bytes=len(complete), sha256=sha(complete),
                step=0)
    return meta, complete


class TestContactThermalPacket(unittest.TestCase):
    def test_full_grid_and_volume_table(self) -> None:
        meta, raw = packet()
        result = validate_packet(meta, raw, 0x140000000, 123, 0)
        self.assertEqual(result['step'], 0)
        self.assertEqual(result['active_contacts'], 1)
        self.assertEqual(len(result['volume_axis_sha256']), 3)

    def test_rejects_misaligned_axis_payload(self) -> None:
        meta, raw = packet()
        meta['ranges'][10]['size'] -= 8
        with self.assertRaisesRegex(ValueError, 'volume axis allocation'):
            validate_packet(meta, raw, 0x140000000, 123, 0)

    def test_constructor_to_first_active_sector_sequence(self) -> None:
        phases = [('constructor_sector', edge, 0)
                  for _ in range(8) for edge in ('enter', 'leave')]
        phases.append(('constructor', 'leave', 0))
        for step in (1, 2):
            phases.append(('runtime', 'enter', step))
            phases.extend(('runtime_collision', edge, step)
                          for edge in ('enter', 'leave'))
            if step == 2:
                phases.extend(('runtime_sector', edge, step)
                              for edge in ('enter', 'leave'))
            for name in ('runtime_contacts', 'runtime_gas'):
                phases.extend((name, edge, step) for edge in ('enter', 'leave'))
            phases.append(('runtime', 'leave', step))
        before = {'controller': hex(0x140000000 - 0x1f8),
                  'target_tgm': 'C:/pTool/r1.tgm',
                  'source_sha256': 'synthetic', 'tgm_sha256': 'synthetic'}
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / 'start.json').write_text(json.dumps({
                'kind': 'start', 'runtime': hex(0x140000000), 'thread': 123,
                'filename': 'pTool\\r1.tgm'}), encoding='utf-8')
            (folder / 'completion.json').write_text(json.dumps({
                'packets': len(phases), 'runtime': hex(0x140000000),
                'thread': 123, 'constructor_sectors': 8,
                'runtime_steps': 2, 'runtime_sectors': 1,
                'first_active_step': 1, 'target_step': 2,
                'target_step_sectors': 1}), encoding='utf-8')
            for index, (phase, edge, step) in enumerate(phases):
                meta, raw = packet()
                meta.update(sequence=index, phase=phase, edge=edge, step=step)
                if phase == 'runtime' and edge == 'enter':
                    meta['xmm1'] = struct.pack('<d', 1 / 2400).hex()
                stem = f'{index:03d}'
                (folder / (stem + '.json')).write_text(json.dumps(meta),
                                                      encoding='utf-8')
                (folder / (stem + '.bin')).write_bytes(raw)
            result = validate_directory(folder, before, 'synthetic')
            self.assertEqual(result['runtime_steps'], 2)
            self.assertEqual(result['first_active_step'], 1)
            self.assertEqual(result['first_active_sector_step'], 2)


if __name__ == '__main__':
    unittest.main()
