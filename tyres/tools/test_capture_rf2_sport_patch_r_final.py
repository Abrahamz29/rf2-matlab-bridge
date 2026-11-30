"""Offline packet audit using native test inputs and an explicitly synthetic R."""
from __future__ import annotations

import json
from pathlib import Path
import struct
import unittest

from capture_rf2_qsa_matrix import digest
from capture_rf2_sport_patch_r_final import decode_packet, HEADER, TESTS
from tyres.reconstruction.qsa_volume import patch_r_from_test_records


FIXTURE = Path(__file__).resolve().parents[1] / 'output/reconstruction/sport225-onepoint-patch-case0-20261130'


@unittest.skipUnless(FIXTURE.is_dir(), 'Retained Sport225 native test fixture unavailable')
class FinalPacketTest(unittest.TestCase):
    def test_hook_gates_match_successful_same_phase_recorder(self):
        tools = Path(__file__).resolve().parent
        old_hook = (tools/'capture_rf2_sport_patch_case0.js').read_text(encoding='utf-8')
        new_hook = (tools/'capture_rf2_sport_patch_r_final.js').read_text(encoding='utf-8')
        self.assertIn("qsa.readU8()!==0||controller.add(0x23a4).readU8()!==1", old_hook)
        self.assertIn("ctl.add(0x23a4).readU8()!==(running?1:0)||qsa.readU8()!==0", new_hook)
        self.assertIn("onLeave(ret)", old_hook)
        self.assertIn("onLeave(ret)", new_hook)

    def make_packet(self):
        old_meta = json.loads((FIXTURE/'patch-ranges.json').read_text(encoding='utf-8'))
        old_raw = (FIXTURE/'patch.bin').read_bytes()
        spans = {row['label']: old_raw[row['offset']:row['offset']+row['size']]
                 for row in old_meta['ranges']}
        headers = [spans[f'record_header_{i}'] for i in range(TESTS)]
        centers = [struct.unpack_from('<d', spans[f'record_samples_{i}'],
                                      node*0x1a0+0xc0)[0]
                   for i in (0, 9) for node in (24, 24)]
        samples = [struct.unpack_from('<2d', h, 0x88) for h in headers]
        predicted = patch_r_from_test_records(
            struct.unpack_from('<16d', headers[0]),
            struct.unpack_from('<16d', headers[9]),
            centers[:2], centers[2:], samples)['patch_r16']
        raw = (struct.pack('<16d', *predicted) + b''.join(headers) +
               struct.pack('<4d', *centers))
        before = json.loads((FIXTURE/'before.json').read_text(encoding='utf-8'))
        meta = {'kind': 'patch_r_final', 'test_id': 14, 'case_index': 0,
                'qsa': before['qsa'], 'controller': before['controller'],
                'thread': 1, 'record_address': '0x10000',
                'total_bytes': len(raw), 'sha256': digest(raw)}
        return meta, raw, before

    def test_synthetic_output_is_exact_and_bit_change_is_found(self):
        meta, raw, before = self.make_packet()
        result = decode_packet(meta, raw, before)
        self.assertEqual((result['exact_fields'], result['field_count']), (16, 16))
        changed = bytearray(raw)
        changed[10*8] ^= 1
        meta['sha256'] = digest(changed)
        result = decode_packet(meta, changed, before)
        self.assertEqual(result['exact_fields'], 15)
        self.assertFalse(result['exact_by_index'][10])

    def test_digest_rejects_packet_change(self):
        meta, raw, before = self.make_packet()
        changed = bytearray(raw)
        changed[0] ^= 1
        with self.assertRaisesRegex(ValueError, 'identity/digest'):
            decode_packet(meta, changed, before)


if __name__ == '__main__':
    unittest.main()
