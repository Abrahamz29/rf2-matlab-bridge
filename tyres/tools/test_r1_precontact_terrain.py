"""Synthetic combined-recorder validation; no Frida attach."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest

from tyres.tools.capture_r1_precontact_terrain import (
    signatures, validate_combined_directory, verify_combined_static,
)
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
    material_raw = struct.pack('<Q', 0)
    (directory / 'terrain_materials.bin').write_bytes(material_raw)
    (directory / 'terrain_materials-ranges.json').write_text(json.dumps(dict(
        kind='snapshot', phase='terrain_materials', runtime='0x100000',
        thread=123, frame='0x200000', terrain='0x300000', image_base='0x140000000',
        caller_r9='0x300000', caller_return=CALLER, material_base='0x0',
        material_count=0, primitive_count=1, total_bytes=8,
        sha256=hashlib.sha256(material_raw).hexdigest(), ranges=[
            dict(label='material pointer', address='0x3000b0', offset=0, size=8)])))
    raw = bytearray(1568)
    struct.pack_into('<Q', raw, 0, 0x810000)
    source_meta = json.loads((directory / 'terrain_input-ranges.json').read_text())
    (directory / 'terrain_grid_output.bin').write_bytes(raw)
    (directory / 'terrain_grid_output-ranges.json').write_text(json.dumps(dict(
        kind='snapshot', phase='terrain_grid_output', runtime='0x100000',
        thread=123, frame='0x200000', terrain='0x300000',
        image_base=source_meta['image_base'], caller_r9=source_meta['caller_r9'],
        caller_return=CALLER,
        total_bytes=1568, sha256=hashlib.sha256(raw).hexdigest(), ranges=[
            dict(label='post sample pointer grid', address='0x2000f0', offset=0, size=392),
            dict(label='post sample position grid', address='0x200410', offset=392, size=1176)])))
    height = bytearray(3160)
    struct.pack_into('<QdfI', height, 0, 0x900000, 3.141592653589793, 1.0, 49)
    struct.pack_into('<QIfdffdddd', height, 24, 0x810000, 0, 1.0, 1.0,
                     0.25, 0.0, 0.0, 0.0, 0.0, 0.0)
    (directory / 'terrain_height_inputs.bin').write_bytes(height)
    (directory / 'terrain_height_inputs-ranges.json').write_text(json.dumps(dict(
        kind='snapshot', phase='terrain_height_inputs', runtime='0x100000',
        thread=123, frame='0x200000', terrain='0x300000',
        image_base=source_meta['image_base'], caller_r9=source_meta['caller_r9'],
        caller_return=CALLER, format='header24_slots49x64',
        material_base='0x900000', nonnull_count=1,
        source_addresses=dict(materials='0x141da12c8', pi='0x14100b148',
                              k='0x14100a4b0'),
        total_bytes=len(height), sha256=hashlib.sha256(height).hexdigest())))
    corrected = bytearray(raw)
    # Only the Y coordinate of one of the 49 positions may change.
    struct.pack_into('<d', corrected, 392 + 8, 0.25)
    (directory / 'terrain_grid_corrected.bin').write_bytes(corrected)
    (directory / 'terrain_grid_corrected-ranges.json').write_text(json.dumps(dict(
        kind='snapshot', phase='terrain_grid_corrected', runtime='0x100000',
        thread=123, frame='0x200000', terrain='0x300000',
        image_base=source_meta['image_base'], caller_r9=source_meta['caller_r9'],
        caller_return=CALLER, total_bytes=1568,
        sha256=hashlib.sha256(corrected).hexdigest(), ranges=[
            dict(label='corrected pointer grid', address='0x2000f0', offset=0, size=392),
            dict(label='corrected position grid', address='0x200410', offset=392, size=1176)])))
    (directory / 'completion.json').write_text(json.dumps(dict(
        kind='complete', runtime='0x100000', thread=123, caller_return=CALLER,
        triangles=1, consumed=1)))


class CombinedRecorderTests(unittest.TestCase):
    def test_signatures_merge_without_collision(self):
        values = signatures()
        self.assertEqual(len(values), len(set(rva for rva, _ in values)))
        self.assertIn(0x98f150, dict(values))
        self.assertIn(0x9906b8, dict(values))
        self.assertIn(0x990765, dict(values))
        self.assertIn(0x990724, dict(values))
        self.assertIn(0x9ac770, dict(values))
        self.assertEqual(verify_combined_static()['combined_code_signatures'], len(values))

    def test_full_synthetic_sequence(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _combined(path)
            result = validate_combined_directory(path, runtime='0x100000', base='0x140000000')
            self.assertEqual(result['terrain']['triangle_count'], 1)
            self.assertEqual(result['precontact']['thread'], 123)
            self.assertEqual(result['material_count'], 0)
            self.assertEqual(result['corrected_y_count'], 1)
            self.assertEqual(result['height_inputs']['corrected_height_exact_slots'], 49)
            self.assertEqual(result['height_inputs']['helper_argument_exact_slots'], 1)

    def test_special_grid_materials_captured(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _combined(path)
            data = bytearray((path / 'terrain_input.bin').read_bytes())
            primitive_start = 1816 + 32
            data[primitive_start + 12] = 8
            data[primitive_start + 19] = 3
            (path / 'terrain_input.bin').write_bytes(data)
            input_meta_path = path / 'terrain_input-ranges.json'
            input_meta = json.loads(input_meta_path.read_text())
            input_meta['sha256'] = hashlib.sha256(data).hexdigest()
            input_meta_path.write_text(json.dumps(input_meta))
            material_raw = struct.pack('<Q4f', 0x900000, 1., 2., 3., 4.)
            (path / 'terrain_materials.bin').write_bytes(material_raw)
            material_meta_path = path / 'terrain_materials-ranges.json'
            material_meta = json.loads(material_meta_path.read_text())
            material_meta.update(material_base='0x900000', material_count=4,
                                 total_bytes=len(material_raw),
                                 sha256=hashlib.sha256(material_raw).hexdigest())
            material_meta['ranges'].append(dict(label='material heights',
                address='0x900000', offset=8, size=16))
            material_meta_path.write_text(json.dumps(material_meta))
            height_path = path / 'terrain_height_inputs.bin'
            height = bytearray(height_path.read_bytes())
            struct.pack_into('<I', height, 24 + 8, 3)
            height_path.write_bytes(height)
            height_meta_path = path / 'terrain_height_inputs-ranges.json'
            height_meta = json.loads(height_meta_path.read_text())
            height_meta['sha256'] = hashlib.sha256(height).hexdigest()
            height_meta_path.write_text(json.dumps(height_meta))
            observed = validate_combined_directory(path, runtime='0x100000', base='0x140000000')
            self.assertEqual(observed['material_count'], 4)
            material_meta['material_count'] = 3
            material_meta_path.write_text(json.dumps(material_meta))
            with self.assertRaisesRegex(ValueError, 'material'):
                validate_combined_directory(path, runtime='0x100000', base='0x140000000')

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

    def test_corrected_grid_xz_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _combined(path)
            raw = bytearray((path / 'terrain_grid_corrected.bin').read_bytes())
            struct.pack_into('<d', raw, 392, 1.0)
            (path / 'terrain_grid_corrected.bin').write_bytes(raw)
            meta_path = path / 'terrain_grid_corrected-ranges.json'
            meta = json.loads(meta_path.read_text())
            meta['sha256'] = hashlib.sha256(raw).hexdigest()
            meta_path.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, 'X/Z'):
                validate_combined_directory(path, runtime='0x100000', base='0x140000000')

    def test_null_pointer_height_change_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _combined(path)
            raw = bytearray((path / 'terrain_grid_corrected.bin').read_bytes())
            struct.pack_into('<d', raw, 392 + 24 + 8, 0.5)
            (path / 'terrain_grid_corrected.bin').write_bytes(raw)
            meta_path = path / 'terrain_grid_corrected-ranges.json'
            meta = json.loads(meta_path.read_text())
            meta['sha256'] = hashlib.sha256(raw).hexdigest()
            meta_path.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, 'Null-pointer'):
                validate_combined_directory(path, runtime='0x100000', base='0x140000000')

    def test_height_return_mismatch_is_reported_without_losing_capture(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _combined(path)
            raw_path = path / 'terrain_height_inputs.bin'
            raw = bytearray(raw_path.read_bytes())
            struct.pack_into('<f', raw, 24 + 24, 0.5)
            raw_path.write_bytes(raw)
            meta_path = path / 'terrain_height_inputs-ranges.json'
            meta = json.loads(meta_path.read_text())
            meta['sha256'] = hashlib.sha256(raw).hexdigest()
            meta_path.write_text(json.dumps(meta))
            observed = validate_combined_directory(path, runtime='0x100000', base='0x140000000')
            self.assertEqual(observed['height_inputs']['corrected_height_exact_slots'], 48)

    def test_height_material_identity_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            _combined(path)
            raw_path = path / 'terrain_height_inputs.bin'
            raw = bytearray(raw_path.read_bytes())
            struct.pack_into('<I', raw, 24 + 8, 1)
            raw_path.write_bytes(raw)
            meta_path = path / 'terrain_height_inputs-ranges.json'
            meta = json.loads(meta_path.read_text())
            meta['sha256'] = hashlib.sha256(raw).hexdigest()
            meta_path.write_text(json.dumps(meta))
            with self.assertRaisesRegex(ValueError, 'material ID'):
                validate_combined_directory(path, runtime='0x100000', base='0x140000000')


if __name__ == '__main__':
    unittest.main()
