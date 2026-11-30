"""Synthetic packet corruption checks for the new six-row broadphase gate."""
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tyres.tools.capture_r1_broadphase_chain import sha, validate_broadphase
from tyres.tools.compare_r1_broadphase_chain import query_bytes, SparseSegments

RT, FP, TERRAIN, CALLER = (hex(v) for v in (0x100000, 0x200000, 0x300000, 0x800000))
ROOT, SEGMENTS, MAPPING, INVERSE = (0x400000, 0x500000, 0x600000, 0x700000)


def write(folder, name, entries, *, row=None, count=None, ids=None, **extra):
    raw = bytearray()
    ranges = []
    for address, data, label in entries:
        ranges.append(dict(address=hex(address), offset=len(raw), size=len(data), label=label))
        raw.extend(data)
    meta = dict(kind='snapshot', phase=name, runtime=RT, thread=123,
                frame=FP, terrain=TERRAIN, caller_return=CALLER,
                total_bytes=len(raw), sha256=sha(raw), ranges=ranges, **extra)
    if row is not None:
        meta['row'] = row
        meta['index_count'] = count
    if ids is not None:
        meta['segment_ids'] = ids
    (folder / f'{name}.bin').write_bytes(raw)
    (folder / f'{name}-ranges.json').write_text(json.dumps(meta), encoding='utf-8')


def fixture(folder: Path, *, first_nonempty=False):
    rt, fp = int(RT, 16), int(FP, 16)
    header = bytearray(40)
    for offset, value in ((0, ROOT), (16, SEGMENTS), (24, MAPPING), (32, INVERSE)):
        struct.pack_into('<Q', header, offset, value)
    struct.pack_into('<I', header, 8, 1)
    write(folder, 'segment_bvh', [
        (rt + 0xde8, header, 'segment BVH header'),
        (ROOT, bytes(32), 'updated segment BVH nodes'),
        (MAPPING, bytes(1008), 'source to slot map'),
        (INVERSE, bytes(1008), 'slot to source map'),
        (rt + 0x728, struct.pack('<d', 2.), 'inverse row spacing'),
    ], node_count=1, root=hex(ROOT), segments=hex(SEGMENTS),
        mapping=hex(MAPPING), inverse=hex(INVERSE))
    slab = fp + 0x1b20
    for i in range(6):
        n = int(i == 0 and first_nonempty)
        entries = [(fp - 0x70, struct.pack('<6f', 0., 0., 0., 1., 1., 1.),
                    'binary32 row query'),
                   (fp + 0x420 + i * 7 * 24, struct.pack('<d', 0.), 'row origin')]
        if n:
            entries += [(slab, struct.pack('<I', 0), 'ordered broadphase indices'),
                        (SEGMENTS, struct.pack('<6d', 0., 0., 0., 1., 1., 1.),
                         'referenced segment 0')]
        write(folder, f'broadphase_query_{i}', entries, row=i * 7,
              count=n, ids=[0] if n else [], query_address=hex(fp - 0x70))
        starts = [slab + (j + 1) * n * 4 for j in range(6)]
        ends = starts.copy()
        out = [(fp, struct.pack('<6Q', *starts), 'six bucket starts'),
               (fp + 0x50, struct.pack('<6Q', *ends), 'six bucket ends')]
        if n:
            ends[0] += 4
            out[1] = (fp + 0x50, struct.pack('<6Q', *ends), 'six bucket ends')
            out.append((starts[0], struct.pack('<I', 0), 'ordered bucket 0'))
        write(folder, f'broadphase_buckets_{i}', out, row=i * 7, count=n)


class BroadphaseGateTest(unittest.TestCase):
    def check(self, path):
        return validate_broadphase(path, runtime=RT, thread=123, frame=FP,
                                   terrain=TERRAIN, caller=CALLER)

    def test_six_empty_rows_are_a_valid_native_observation(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            fixture(path)
            result = self.check(path)
            self.assertEqual([row['count'] for row in result['rows']], [0] * 6)

    def test_one_nonempty_row_retains_order_and_segment(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            fixture(path, first_nonempty=True)
            result = self.check(path)
            self.assertEqual(result['rows'][0]['count'], 1)
            self.assertEqual(result['rows'][0]['bucket_count'], 1)

    def test_tampered_query_hash_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            fixture(path)
            p = path / 'broadphase_query_2.bin'
            raw = bytearray(p.read_bytes())
            raw[0] ^= 1
            p.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, 'identity/hash'):
                self.check(path)

    def test_wrong_row_order_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            fixture(path)
            p = path / 'broadphase_query_4-ranges.json'
            meta = json.loads(p.read_text(encoding='utf-8'))
            meta['row'] = 27
            p.write_text(json.dumps(meta), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'query layout'):
                self.check(path)

    def test_source_query_keeps_binary32_row_bounds(self):
        grid = [(0., float(i), 0.) for i in range(49)]
        grid[0] = (-0.3, 0., -0.5)
        grid[13] = (0.7, 13., 0.5)
        bounds = struct.unpack('<6f', query_bytes(tuple(grid), 0))
        self.assertEqual(bounds[0], struct.unpack('<f', struct.pack('<f', -0.3))[0])
        self.assertEqual(bounds[1], 0.)
        self.assertEqual(bounds[4], 13.)
        self.assertEqual(bounds[5], 0.5)

    def test_sparse_segment_lookup_requires_captured_id(self):
        sparse = SparseSegments({1000: (0.,) * 6})
        self.assertEqual(sparse[1000], (0.,) * 6)
        with self.assertRaisesRegex(ValueError, 'uncaptured segment'):
            _ = sparse[0]


if __name__ == '__main__':
    unittest.main()
