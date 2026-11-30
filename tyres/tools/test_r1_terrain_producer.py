"""Synthetic packet tests for aac590 recorder schema; no native attach."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tyres.tools.rf2_r1_terrain_producer_schema import validate_directory


def _write(directory, phase, data, ranges, **metadata):
    raw = bytes(data)
    (directory / (phase + '.bin')).write_bytes(raw)
    meta = dict(kind='snapshot', phase=phase, runtime='0x100000',
                thread=123, frame='0x200000', terrain='0x300000',
                image_base='0x140000000', caller_r9='0x300000',
                total_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                ranges=ranges, **metadata)
    (directory / (phase + '-ranges.json')).write_text(json.dumps(meta))


def _ranges(*items):
    offset = 0
    result = []
    for label, address, size in items:
        result.append(dict(label=label, address=hex(address), offset=offset, size=size))
        offset += size
    return result


def _fixture(directory):
    data = bytearray(1816 + 32 + 24 + 3*64)
    struct.pack_into('<Q', data, 0x68, 0x800000)
    struct.pack_into('<I', data, 0x70, 1)
    struct.pack_into('<Q', data, 0x80, 0x810000)
    struct.pack_into('<I', data, 0x88, 1)
    struct.pack_into('<I', data, 0x8c, 3)
    struct.pack_into('<Q', data, 0x98, 0x400000)
    struct.pack_into('<2Q', data, 1800, 0x500000, 0x500000)
    _write(directory, 'terrain_input', data, _ranges(
        ('terrain header', 0x300000, 168), ('query', 0x600040, 64),
        ('sample pointer grid', 0x2000f0, 392),
        ('sample position grid', 0x200410, 1176),
        ('triangle vector header', 0x100da0, 16),
        ('terrain BVH nodes', 0x800000, 32),
        ('terrain primitives', 0x810000, 24),
        ('terrain vertices', 0x400000, 192)),
        resolution=7, stack='0x600000', xmm3_low64='000000000000f03f',
        owner_mode='supplied', nodes=1, primitives=1, vertices=3,
        nodeBase='0x800000', primitiveBase='0x810000', vertexBase='0x400000')
    output = bytearray(108)
    struct.pack_into('<2Q', output, 0, 0x500000, 0x500008)
    struct.pack_into('<Q', output, 16, 0x700000)
    struct.pack_into('<3I', output, 24, 0, 1, 2)
    for j, vertex in enumerate(((1., 2., 3.), (4., 5., 6.), (7., 8., 9.))):
        struct.pack_into('<3d', output, 36 + 24*j, *vertex)
    _write(directory, 'terrain_output', output, _ranges(
        ('triangle vector header', 0x100da0, 16),
        ('triangle pointers', 0x500000, 8),
        ('triangle indices 0', 0x700000, 12),
        ('triangle vertex 0.0', 0x400018, 24),
        ('triangle vertex 0.1', 0x400058, 24),
        ('triangle vertex 0.2', 0x400098, 24)),
        triangle_count=1, vertex_base='0x400000',
        primitives=['0x700000'], vertex_indices=[[0, 1, 2]])
    (directory / 'completion.json').write_text(json.dumps(dict(kind='complete', triangles=1, consumed=1)))


class TerrainProducerSchemaTests(unittest.TestCase):
    def test_one_triangle(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _fixture(path)
            result = validate_directory(path, runtime='0x100000')
            self.assertEqual((result['status'], result['triangle_count']), ('captured', 1))

    def test_lazy_triangle_vector_allocation(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _fixture(path)
            raw = bytearray((path / 'terrain_input.bin').read_bytes())
            struct.pack_into('<2Q', raw, 1800, 0, 0)
            (path / 'terrain_input.bin').write_bytes(raw)
            meta_path = path / 'terrain_input-ranges.json'
            meta = json.loads(meta_path.read_text())
            meta['sha256'] = hashlib.sha256(raw).hexdigest()
            meta_path.write_text(json.dumps(meta))
            result = validate_directory(path, runtime='0x100000')
            self.assertEqual(result['triangle_count'], 1)

    def test_tampered_vertex_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _fixture(path)
            raw = bytearray((path / 'terrain_output.bin').read_bytes())
            raw[-1] ^= 1
            (path / 'terrain_output.bin').write_bytes(raw)
            with self.assertRaisesRegex(ValueError, 'hash'):
                validate_directory(path, runtime='0x100000')

    def test_wrong_vertex_pointer_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _fixture(path)
            meta_path = path / 'terrain_output-ranges.json'
            meta = json.loads(meta_path.read_text())
            meta['ranges'][-1]['address'] = '0x400099'
            meta_path.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, 'provenance'):
                validate_directory(path, runtime='0x100000')

    def test_cross_frame_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _fixture(path)
            meta_path = path / 'terrain_output-ranges.json'
            meta = json.loads(meta_path.read_text())
            meta['frame'] = '0x200100'
            meta_path.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, 'identity'):
                validate_directory(path, runtime='0x100000')

    def test_owner_branch_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _fixture(path)
            meta_path = path / 'terrain_input-ranges.json'
            meta = json.loads(meta_path.read_text())
            meta['owner_mode'] = 'global-fallback'
            meta_path.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, 'owner'):
                validate_directory(path, runtime='0x100000')

    def test_vertex_count_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _fixture(path)
            meta_path = path / 'terrain_input-ranges.json'
            meta = json.loads(meta_path.read_text())
            meta['vertices'] = 2
            meta_path.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, 'layout'):
                validate_directory(path, runtime='0x100000')


if __name__ == '__main__':
    unittest.main()
