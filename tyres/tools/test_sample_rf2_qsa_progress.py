"""Small offline contracts for the bounded live-progress decoder."""
import math
import struct
import unittest

from .sample_rf2_qsa_progress import (STATE_BYTES, STATE_COUNT, STRIDE,
                                      decode_force_norms, sample)


class ProgressDecoderTests(unittest.TestCase):
    def test_force_norm_max_and_mean_use_all_state_nodes(self):
        raw = bytearray(STATE_BYTES)
        struct.pack_into('<3d', raw, 0, 3.0, 4.0, 0.0)
        struct.pack_into('<3d', raw, (STATE_COUNT - 1) * STRIDE, 0.0, 0.0, -12.0)
        observed = decode_force_norms(raw)
        self.assertEqual(observed['max_force_n'], 12.0)
        self.assertEqual(observed['mean_force_n'], 17.0 / STATE_COUNT)
        self.assertEqual(observed['max_plus_mean_n'], 12.0 + 17.0 / STATE_COUNT)

    def test_nonfinite_and_wrong_length_rejected(self):
        raw = bytearray(STATE_BYTES)
        struct.pack_into('<d', raw, 7 * STRIDE, math.inf)
        with self.assertRaisesRegex(ValueError, 'Nonfinite'):
            decode_force_norms(raw)
        with self.assertRaisesRegex(ValueError, 'length'):
            decode_force_norms(raw[:-1])

    def test_sample_cap_before_process_access(self):
        with self.assertRaisesRegex(ValueError, 'At most eight'):
            sample(57124, None, 9, 0)


if __name__ == '__main__':
    unittest.main()
