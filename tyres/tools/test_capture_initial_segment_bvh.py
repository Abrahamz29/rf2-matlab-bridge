import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tyres.tools.capture_initial_segment_bvh import validate, verify_static


BASE = '0x140000000'
RUNTIME = '0x200000'
CONTAINER = hex(int(RUNTIME, 16) + 0xde8)
RETURN = hex(int(BASE, 16) + 0x9af96a)


def write_phase(folder, phase, *, bad_map=False):
    before = phase == 'entry'
    nodes = 0 if before else 0x60000
    capacity = 0 if before else 495
    segments = 0x40000 if before else 0x70000
    map0 = 0x50000
    map1 = 0x51000
    header = struct.pack('<QIIQQQ', nodes, capacity, 504, segments, map0, map1)
    permutation = list(range(504)) if before else list(reversed(range(504)))
    if bad_map:
        permutation[-1] = permutation[-2]
    items = [('container', int(CONTAINER, 16), header)]
    if not before:
        items.append(('node_allocation', nodes, bytes(capacity*32)))
    items.append(('initial_segments' if before else 'reordered_segments', segments, bytes(24192)))
    items.extend(((f'{phase}_map0', map0, struct.pack('<504H', *permutation)),
                  (f'{phase}_map1', map1, struct.pack('<504H', *permutation))))
    ranges = []
    raw = bytearray()
    for label, address, payload in items:
        ranges.append(dict(label=label, address=hex(address), offset=len(raw), size=len(payload)))
        raw.extend(payload)
    meta = dict(phase=phase, runtime=RUNTIME, container=CONTAINER,
                thread=17, return_address=RETURN, total_bytes=len(raw), ranges=ranges,
                sha256=hashlib.sha256(raw).hexdigest())
    (folder / f'{phase}.bin').write_bytes(raw)
    (folder / f'{phase}-ranges.json').write_text(json.dumps(meta), encoding='utf-8')


class InitialBvhRecorderTests(unittest.TestCase):
    def test_static_signatures_match_retained_image(self):
        self.assertEqual(verify_static()['signatures'], 3)

    def test_pair_accepts_same_load_permutations(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            write_phase(folder, 'entry')
            write_phase(folder, 'return')
            (folder / 'completion.json').write_text(json.dumps(dict(
                kind='complete', runtime=RUNTIME, container=CONTAINER, thread=17,
                return_address=RETURN, capacity=495)), encoding='utf-8')
            result = validate(folder, RUNTIME, CONTAINER, BASE)
            self.assertEqual(result['capacity'], 495)
            self.assertEqual(result['reordered_map0_prefix'][0], 503)
            write_phase(folder, 'return', bad_map=True)
            with self.assertRaisesRegex(ValueError, 'permutation'):
                validate(folder, RUNTIME, CONTAINER, BASE)


if __name__ == '__main__':
    unittest.main()
