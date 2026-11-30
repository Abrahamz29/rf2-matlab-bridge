import struct
import unittest
from pathlib import Path

from tyres.reconstruction.runtime_initial_bvh import (
    build_initial_bvh, node_bytes, records_from_bytes, reordered_bytes,
)
from tyres.tools.compare_initial_segment_bvh import compare


CAPTURE = Path('tyres/output/reconstruction/r1-initial-bvh-20261130-55164')


class InitialBvhTests(unittest.TestCase):
    def test_native_same_load_full_byte_parity(self):
        if not (CAPTURE / 'entry.bin').is_file():
            self.skipTest('Local bounded native initial BVH packet unavailable')
        result = compare(CAPTURE)
        self.assertEqual(result['identity']['entry_sha256'],
                         'a4bfb0ca50902228d0e7b520e13e800e83fac2516e71b3e9b572cb9025f0ed2a')
        self.assertEqual(result['identity']['return_sha256'],
                         '4ad35abca29b46c6bfa46d658282df81aff857d1606bcdcf62417cb427f59db0')
        self.assertEqual(result['topology']['exact_leaf_and_tail'], 495)
        for row in result['comparisons'].values():
            self.assertEqual(row['exact_words'], row['words'])

    def test_signed_zero_and_tree_invariants(self):
        raw = bytearray(504*48)
        for i in range(504):
            struct.pack_into('<6d', raw, i*48, float(i), 0.0, 0.0,
                             float(i)+0.5, -0.0, 0.25)
        records = records_from_bytes(raw)
        self.assertEqual(struct.pack('<f', records[0].low[1]), b'\0\0\0\x80')
        built = build_initial_bvh(bytes(raw))
        self.assertEqual(len(built['nodes']), 495)
        self.assertEqual(len(node_bytes(built['nodes'])), 495*32)
        self.assertEqual(sorted(built['slot_to_source']), list(range(504)))
        self.assertEqual(len(reordered_bytes(raw, built['slot_to_source'])), 504*48)


if __name__ == '__main__':
    unittest.main()
