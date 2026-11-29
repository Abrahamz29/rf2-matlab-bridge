"""Synthetic raw-epoch checks for the bounded 504-segment native oracle."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from rf2_segment_producer_schema import decode_pair, INPUT_LAYOUT, OUTPUT_LAYOUT
from compare_native_segment_producer import compare
from capture_rf2_qsa_snapshot import EXPECTED_SOURCE
from runtime_segment_producer import produce_segments


RUNTIME = 0x50000000
FRAME = 0x60000000
STACK = FRAME - 0x2b8
BASE = 0x140000000
SEGMENTS = 0x70000000
MAPPING = 0x71000000
PROFILES = tuple((0.1 * (j + 1), 0.03 * (j + 1), 0., 0.) for j in range(7))
POSITION = (1., 2., 3.)
ORIENTATION = (1., 0., 0., 0., 1., 0., 0., 0., 1.)
PAIRS = ((1., 0.),) * 72
MAP = tuple(range(504))


def fixture():
    table = [0.] * 432
    for angle, (a, b) in enumerate(PAIRS):
        index = (angle // 9) * 54 + (angle % 9) * 6
        table[index:index+2] = a, b
    input_items = (
        (RUNTIME + 0x1080, b''.join(struct.pack('<4f', *p) for p in PROFILES)),
        (FRAME + 0x40, struct.pack('<3d', *POSITION)),
        (FRAME + 0x90, struct.pack('<9d', *ORIENTATION)),
        (RUNTIME + 0x710, struct.pack('<d', 0.02)),
        (STACK + 0x5350, struct.pack('<d', 0.)),
        (BASE + 0x1645b50, struct.pack('<432d', *table)),
        (RUNTIME + 0xdf8, struct.pack('<2Q', SEGMENTS, MAPPING)),
        (MAPPING, struct.pack('<504H', *MAP)),
    )
    expected = produce_segments(PROFILES, POSITION, ORIENTATION, PAIRS, 0.02, 0., MAP)
    segment_data = b''.join(struct.pack('<6d', *a, *b) for a, b in expected)
    output_items = ((SEGMENTS, segment_data),
                    (RUNTIME + 0xdf8, struct.pack('<2Q', SEGMENTS, MAPPING)))
    def phase(name, items, layout):
        raw = b''.join(data for _, data in items)
        ranges = []
        offset = 0
        for (address, data), (label, size) in zip(items, layout):
            assert len(data) == size
            ranges.append(dict(address=hex(address), size=size, offset=offset, label=label))
            offset += size
        metadata = dict(phase=name, runtime=hex(RUNTIME), thread=17,
                        frame=hex(FRAME), stack=hex(STACK),
                        total_bytes=len(raw), ranges=ranges,
                        sha256=hashlib.sha256(raw).hexdigest())
        return metadata, raw
    input_meta, input_raw = phase('producer_input', input_items, INPUT_LAYOUT)
    output_meta, output_raw = phase('producer_output', output_items, OUTPUT_LAYOUT)
    output_meta.update(fifth_argument_stack_reused=True, first_reused_byte=0)
    return input_meta, input_raw, output_meta, output_raw


class SchemaTests(unittest.TestCase):
    def test_exact_synthetic_capture(self):
        mi, bi, mo, bo = fixture()
        decoded = decode_pair(mi, bi, mo, bo, runtime=hex(RUNTIME), base=hex(BASE))
        self.assertEqual(len(decoded['segments']), 504)
        self.assertEqual(decoded['segments'][0][0][0],
                         1. + struct.unpack('<f', struct.pack('<f', 0.1))[0])

    def test_cross_frame_and_hash_rejected(self):
        mi, bi, mo, bo = fixture()
        mo = dict(mo, frame=hex(FRAME + 1))
        with self.assertRaisesRegex(ValueError, 'Thread/frame'):
            decode_pair(mi, bi, mo, bo, runtime=hex(RUNTIME), base=hex(BASE))
        mo = dict(mo, frame=hex(FRAME))
        with self.assertRaisesRegex(ValueError, 'hash'):
            decode_pair(mi, bi[:-1] + bytes([bi[-1] ^ 1]), mo, bo,
                        runtime=hex(RUNTIME), base=hex(BASE))

    def test_pointer_and_mapping_rejected(self):
        mi, bi, mo, bo = fixture()
        bad = dict(mi, ranges=[dict(row) for row in mi['ranges']])
        bad['ranges'][7]['address'] = hex(MAPPING + 2)
        with self.assertRaisesRegex(ValueError, 'map pointer'):
            decode_pair(bad, bi, mo, bo, runtime=hex(RUNTIME), base=hex(BASE))
        mutated = bytearray(bi)
        offset = mi['ranges'][7]['offset']
        struct.pack_into('<H', mutated, offset + 2, 0)
        mi['sha256'] = hashlib.sha256(mutated).hexdigest()
        with self.assertRaisesRegex(ValueError, 'permutation'):
            decode_pair(mi, mutated, mo, bo, runtime=hex(RUNTIME), base=hex(BASE))

    def test_stack_reuse_metadata_bounded(self):
        mi, bi, mo, bo = fixture()
        mo['first_reused_byte'] = 9
        with self.assertRaisesRegex(ValueError, 'stack-reuse'):
            decode_pair(mi, bi, mo, bo, runtime=hex(RUNTIME), base=hex(BASE))

    def test_wrong_stack_object_and_implausible_frame_rejected(self):
        mi, bi, mo, bo = fixture()
        mi.pop('stack'); mo.pop('stack')
        with self.assertRaisesRegex(ValueError, 'Missing predicted frame'):
            decode_pair(mi, bi, mo, bo, runtime=hex(RUNTIME), base=hex(BASE))
        mi, bi, mo, bo = fixture()
        mi['stack'] = mo['stack'] = hex(STACK + 8)
        with self.assertRaisesRegex(ValueError, 'stack-object'):
            decode_pair(mi, bi, mo, bo, runtime=hex(RUNTIME), base=hex(BASE))
        mi, bi, mo, bo = fixture()
        changed = bytearray(bi)
        struct.pack_into('<d', changed, 112 + 8, 1e49)
        mi['sha256'] = hashlib.sha256(changed).hexdigest()
        with self.assertRaisesRegex(ValueError, 'Implausible predicted frame'):
            decode_pair(mi, changed, mo, bo, runtime=hex(RUNTIME), base=hex(BASE))

    def test_full_comparator_first_divergence(self):
        mi, bi, mo, bo = fixture()
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            tgm = root / 'fixture.tgm'
            tgm.write_bytes(b'synthetic tyre identity')
            before = dict(source_sha256=EXPECTED_SOURCE,
                          tgm_sha256=hashlib.sha256(tgm.read_bytes()).hexdigest(),
                          runtime_contacts=dict(runtime=hex(RUNTIME)),
                          loaded_image_base=hex(BASE))
            manifest = dict(source_sha256=EXPECTED_SOURCE,
                            tgm_sha256=before['tgm_sha256'],
                            configuration=dict(runtime=hex(RUNTIME), base=hex(BASE)),
                            raw_sha256=dict(producer_input=mi['sha256'], producer_output=mo['sha256']))
            completion = dict(kind='complete', runtime=hex(RUNTIME), thread=17,
                              frame=hex(FRAME), stack=hex(STACK))
            def save(name, value):
                (root / name).write_text(json.dumps(value), encoding='utf-8')
            for name, value in (('before.json', before), ('manifest.json', manifest),
                                ('completion.json', completion),
                                ('producer_input-ranges.json', mi),
                                ('producer_output-ranges.json', mo)):
                save(name, value)
            (root / 'producer_input.bin').write_bytes(bi)
            (root / 'producer_output.bin').write_bytes(bo)
            result = compare(root, tgm)
            self.assertEqual((result['status'], result['exact_fields']), ('exact', 3024))
            changed = bytearray(bo)
            struct.pack_into('<d', changed, 8, 42.)
            mo['sha256'] = hashlib.sha256(changed).hexdigest()
            manifest['raw_sha256']['producer_output'] = mo['sha256']
            save('producer_output-ranges.json', mo)
            save('manifest.json', manifest)
            (root / 'producer_output.bin').write_bytes(changed)
            result = compare(root, tgm)
            self.assertEqual(result['status'], 'divergent')
            self.assertEqual(result['first_divergence']['slot'], 0)
            self.assertEqual(result['first_divergence']['axis'], 'y')


if __name__ == '__main__':
    unittest.main()
