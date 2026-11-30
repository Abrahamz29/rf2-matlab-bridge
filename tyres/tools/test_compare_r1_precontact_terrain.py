"""Combined-manifest integration tests; no native parity is synthesized."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tyres.tools.capture_r1_precontact_terrain import validate_combined_directory
from tyres.tools.compare_r1_precontact_terrain import compare, validate_combined_manifest
from tyres.tools.test_r1_precontact_terrain import _combined


def _fixture(directory):
    _combined(directory)
    (directory / 'before.json').write_text(json.dumps(dict(
        loaded_image_base='0x140000000', runtime_contacts={'runtime': '0x100000'})))
    observation = validate_combined_directory(directory, runtime='0x100000', base='0x140000000')
    (directory / 'manifest.json').write_text(json.dumps(dict(
        configuration={'runtime': '0x100000', 'base': '0x140000000'},
        observation=observation)))
    return observation


class CombinedComparatorTests(unittest.TestCase):
    def test_adapts_verified_hashes_without_terrain_parity_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            observed = _fixture(folder)
            pre = dict(status='exact', identity={'thread': 123}, checks={'fixture': 'mock'})
            with patch('tyres.tools.compare_r1_precontact_terrain.compare_precontact', return_value=pre) as runner:
                result = compare(folder, Path('R1.tgm'), Path('table.json'))
            self.assertEqual(result['status'], 'exact')
            self.assertEqual(result['terrain_oracle']['status'], 'captured_not_replayed')
            self.assertEqual(result['terrain_oracle']['triangle_count'], 1)
            self.assertEqual(runner.call_args.kwargs['manifest_override']['raw_sha256'],
                             observed['precontact']['raw_sha256'])

    def test_manifest_observation_mismatch_stops_before_replay(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            _fixture(folder)
            path = folder / 'manifest.json'
            manifest = json.loads(path.read_text())
            manifest['observation']['terrain']['triangle_count'] = 2
            path.write_text(json.dumps(manifest))
            with patch('tyres.tools.compare_r1_precontact_terrain.compare_precontact') as runner:
                with self.assertRaisesRegex(ValueError, 'observation'):
                    compare(folder, Path('R1.tgm'), Path('table.json'))
            runner.assert_not_called()

    def test_manifest_runtime_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            _fixture(folder)
            path = folder / 'manifest.json'
            manifest = json.loads(path.read_text())
            manifest['configuration']['runtime'] = '0x100001'
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, 'runtime/base'):
                validate_combined_manifest(folder)


if __name__ == '__main__':
    unittest.main()
