"""Synthetic admission checks for the bounded Fy batch barrier decoder."""
import struct
import unittest

from capture_rf2_qsa_batch_progress import decode_packet, digest, STATE_BYTES, GLOBALS, known_frida_jump


QSA = 0x20000000
CONTROLLER = QSA - 0x16a8
BASE = 0x140000000
STATES = 0x40000000
PROFILE = 0x50000000
IDENTITY = {'qsa': hex(QSA), 'controller': hex(CONTROLLER), 'loaded_image_base': hex(BASE)}


def packet(ordinal=0, step=570000, completed=False):
    header = bytearray(0x2a0)
    header[0x40] = 1
    struct.pack_into('<I', header, 4, step)
    struct.pack_into('<II', header, 0x118, 2, 210)
    struct.pack_into('<I', header, 0x258, 3)
    struct.pack_into('<3d', header, 0x10, .13, .8544, 0.0)
    struct.pack_into('<d', header, 0x28, .9993)
    struct.pack_into('<QQ', header, 0x150, STATES, STATES + STATE_BYTES)
    struct.pack_into('<QQ', header, 0x100, PROFILE, PROFILE + 69 * 0x2d0)
    struct.pack_into('<d', header, 0xd0, 336.0)
    states = bytearray(STATE_BYTES)
    struct.pack_into('<d', states, 0, 1.0)
    entries = [(QSA, bytes(header), 'qsa_header'), (QSA + 0xa88, struct.pack('<d', 8.4), 'total_mass'),
               (STATES, bytes(states), 'states')]
    entries.extend((BASE + rva, struct.pack(fmt, 1.0 if fmt == '<d' else 570000), name)
                   for name, rva, fmt in GLOBALS)
    raw = b''
    ranges = []
    for address, data, label in entries:
        ranges.append({'address': hex(address), 'offset': len(raw), 'size': len(data), 'label': label})
        raw += data
    meta = {'kind': 'batch', 'ordinal': ordinal, 'test_id': 3,
            'barrier': '9a46b0@return_9a0b1c', 'criterion_complete': completed,
            'step_counter': step, 'thread': 42, 'qsa': hex(QSA), 'controller': hex(CONTROLLER),
            'state_begin': hex(STATES), 'profile_begin': hex(PROFILE), 'total_bytes': len(raw),
            'ranges': ranges, 'sha256': digest(raw)}
    return meta, raw


class BatchPacketTests(unittest.TestCase):
    def test_only_observed_frida_jump_shape(self):
        base = 0x7ff6ca990000
        self.assertTrue(known_frida_jump('e9a30d65ff66908950104889480855', base))
        self.assertFalse(known_frida_jump('488bc44c8940188950104889480855', base))
        self.assertFalse(known_frida_jump('e9a30d65ff90908950104889480855', base))
        self.assertFalse(known_frida_jump('e9a30d65ff66908950104889480854', base))

    def test_progress_and_consecutive_batches(self):
        first_meta, first_raw = packet()
        first = decode_packet(first_meta, first_raw, IDENTITY)
        self.assertEqual(first['step_counter'], 570000)
        self.assertGreater(first['max_plus_mean_n'], first['threshold_n'])
        self.assertEqual(first['max_force_n'], 1.0)
        self.assertEqual(first['user_dt_multiplier'], .13)
        self.assertEqual(first['ramp'], .8544)
        self.assertEqual(first['damping'], .9993)
        second_meta, second_raw = packet(1, 570100)
        second = decode_packet(second_meta, second_raw, IDENTITY, first)
        self.assertEqual(second['ordinal'], 1)
        self.assertEqual(second['thread'], first['thread'])

    def test_hash_and_step_tamper_rejected(self):
        meta, raw = packet()
        with self.assertRaises(ValueError):
            decode_packet(meta, raw[:-1] + b'\x01', IDENTITY)
        first = decode_packet(meta, raw, IDENTITY)
        second_meta, second_raw = packet(1, 570101)
        with self.assertRaises(ValueError):
            decode_packet(second_meta, second_raw, IDENTITY, first)

    def test_completed_criterion_requires_force_threshold(self):
        meta, raw = packet(completed=True)
        with self.assertRaises(ValueError):
            decode_packet(meta, raw, IDENTITY)

    def test_nonfinite_integration_control_rejected(self):
        meta, raw = packet()
        raw = bytearray(raw)
        struct.pack_into('<d', raw, 0x28, float('nan'))
        meta['sha256'] = digest(raw)
        with self.assertRaisesRegex(ValueError, 'Nonfinite Fy integration control'):
            decode_packet(meta, bytes(raw), IDENTITY)


if __name__ == '__main__':
    unittest.main()
