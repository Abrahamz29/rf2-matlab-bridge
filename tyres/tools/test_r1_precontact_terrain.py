"""Synthetic combined-recorder validation; no Frida attach."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tyres.tools.capture_r1_precontact_terrain import signatures, validate_combined_directory
from tyres.tools.test_r1_terrain_producer import _fixture


CALLER = '0x1407dcff0'


def _combined(directory):
    _fixture(directory)
    for phase in ('entry', 'collision'):
        raw = bytes(0x1408)
        (directory / (phase + '.bin')).write_bytes(raw)
        (directory / (phase + '-ranges.json')).write_text(json.dumps(dict(
            kind='snapshot', phase=phase, runtime='0x100000', address='0x100000',
            thread=123, caller_return=CALLER, total_bytes=len(raw),
            sha256=hashlib.sha256(raw).hexdigest())))
    for phase in ('terrain_input', 'terrain_output'):
        path = directory / (phase + '-ranges.json')
        meta = json.loads(path.read_text())
        meta['caller_return'] = CALLER
        path.write_text(json.dumps(meta))
    raw = bytes(1568)
    (directory / 'terrain_grid_output.bin').write_bytes(raw)
    (directory / 'terrain_grid_output-ranges.json').write_text(json.dumps(dict(
        kind='snapshot', phase='terrain_grid_output', runtime='0x100000',
        thread=123, frame='0x200000', terrain='0x300000', caller_return=CALLER,
        total_bytes=1568, sha256=hashlib.sha256(raw).hexdigest(), ranges=[
            dict(label='post sample pointer grid', address='0x2000f0', offset=0, size=392),
            dict(label='post sample position grid', address='0x200410', offset=392, size=1176)])))
    (directory / 'completion.json').write_text(json.dumps(dict(
        kind='complete', runtime='0x100000', thread=123, caller_return=CALLER,
        triangles=1, consumed=1)))


class CombinedRecorderTests(unittest.TestCase):
    def test_signatures_merge_without_collision(self):
        values = signatures()
        self.assertEqual(len(values), len(set(rva for rva, _ in values)))
        self.assertIn(0x98f150, dict(values))
        self.assertIn(0x9906b8, dict(values))
        self.assertIn(0x9ac770, dict(values))

    def test_full_synthetic_sequence(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _combined(path)
            result = validate_combined_directory(path, runtime='0x100000', base='0x140000000')
            self.assertEqual(result['terrain']['triangle_count'], 1)
            self.assertEqual(result['precontact']['thread'], 123)

    def test_grid_hash_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _combined(path)
            raw = bytearray((path / 'terrain_grid_output.bin').read_bytes())
            raw[0] = 1
            (path / 'terrain_grid_output.bin').write_bytes(raw)
            with self.assertRaisesRegex(ValueError, 'grid'):
                validate_combined_directory(path, runtime='0x100000', base='0x140000000')

    def test_terrain_caller_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _combined(path)
            target = path / 'terrain_input-ranges.json'
            meta = json.loads(target.read_text())
            meta['caller_return'] = '0x1407dcff1'
            target.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, 'caller'):
                validate_combined_directory(path, runtime='0x100000', base='0x140000000')

    def test_missing_grid_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _combined(path)
            (path / 'terrain_grid_output.bin').unlink()
            with self.assertRaises(FileNotFoundError):
                validate_combined_directory(path, runtime='0x100000', base='0x140000000')


if __name__ == '__main__':
    unittest.main()
