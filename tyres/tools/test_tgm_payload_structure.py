import struct
import unittest
from analyze_tgm_payload_structure import compare, describe, swapped_word_doubles

class StructureTests(unittest.TestCase):
    def test_double_word_order(self):
        original = struct.pack('>d', 137895.0)
        payload = original[4:] + original[:4]
        self.assertEqual(swapped_word_doubles(payload), [137895.0])
        self.assertEqual(describe(payload)['double_word_swap_hypothesis']['prefix'][0]['byte_offset'], 0)
    def test_diff_offsets_and_tails(self):
        self.assertEqual(compare(bytes(8), bytes(4)+b'1234'+bytes(4))['changed_word_indices'], [1])
        self.assertEqual(compare(bytes(8),bytes(12))['unpaired_right_bytes'],4)
    def test_truncation(self):
        with self.assertRaises(ValueError): describe(b'123')
        with self.assertRaises(ValueError): swapped_word_doubles(bytes(4))
    def test_float_views(self):
        result=describe(bytes.fromhex('7f80000000000000'))
        self.assertEqual(result['float_interpretations']['big']['nonfinite'],1)
        self.assertEqual(result['zero_words'],1)
if __name__ == '__main__': unittest.main()
