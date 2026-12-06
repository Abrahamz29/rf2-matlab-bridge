"""Exercise the gzip member boundaries without requiring a platform-specific DLL."""

from array import array
import ctypes as ct
import gzip
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.qsa_automated import AdaptiveHistory
from tyres.tools import tyre_build_patch_ultra_v6 as ultra
from tyres.tools.tyre_build_patch_terminal import FastPatchIO


def encode_array(address, count, dims, rank, output, capacity):
    values = iter((ct.c_double * count).from_address(address))

    def nested(level):
        return [next(values) if level == rank - 1 else nested(level + 1) for _ in range(dims[level])]

    try:
        data = json.dumps(nested(0), separators=(",", ":"), allow_nan=False).encode()
    except ValueError:
        return -1
    assert len(data) <= capacity
    ct.memmove(output, data, len(data))
    return len(data)


def checkpoint(cells):
    zero = array('d', (-0., 0., -0.)).tobytes()
    state = SimpleNamespace(positions=((-0., 0., -0.),), masses=(1.,), step_counter=99,
        position_bytes=zero, velocity_bytes=zero, force_bytes=zero, group_cells=(cells, 0),
        rotation_bytes=zero * (30 * cells), plane_offset=0., patch_force=(0., -0.),
        width_parameter=-1., ramp=1., damping=.5)
    return SimpleNamespace(state=state, steps=100, contact=(0.,), history=AdaptiveHistory(100, 0., 0., 0., 0))


class UltraV6Test(unittest.TestCase):
    def setUp(self):
        self.ordinary = object.__new__(FastPatchIO)
        self.ordinary.dll = SimpleNamespace(rf2_qsa_json_array=encode_array)
        self.root = TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        self.provenance = {"tgm_sha256": "0" * 64}

    def save(self, writer, progress, name, **options):
        path = Path(self.root.name) / name
        writer.save(path, progress, self.provenance, **options)
        state = (path / 'state.json.gz').read_bytes()
        control = (path / 'control.json').read_bytes()
        manifest = json.loads((path / 'manifest.json').read_bytes())
        self.assertEqual(manifest, dict(schema=1, provenance=self.provenance,
            state_sha256=hashlib.sha256(state).hexdigest(), control_sha256=hashlib.sha256(control).hexdigest()))
        return state, control

    def test_exact_rotation_boundaries_and_worker_independence(self):
        with ultra.UltraV6Writer(self.ordinary, workers=1) as one, ultra.UltraV6Writer(self.ordinary, workers=6) as six:
            for cells in (0, 280, 281, 561):
                with self.subTest(cells=cells):
                    progress = checkpoint(cells)
                    original, control = self.save(self.ordinary, progress, f'original-{cells}')
                    result = self.save(one, progress, f'one-{cells}')
                    self.assertEqual(result, self.save(six, progress, f'six-{cells}'))
                    self.assertEqual(result, self.save(six, progress, f'one-available-{cells}', workers=1))
                    self.assertEqual(result[1], control)
                    self.assertEqual(gzip.decompress(original), gzip.decompress(result[0]))
                    self.assertEqual(result[0] == original, cells <= 280)

    def test_size_bound_restores_ordinary_writer(self):
        progress = checkpoint(281)
        baseline = self.save(self.ordinary, progress, 'ordinary')
        with patch.object(ultra, '_V6_MAX_COMPRESSED_BYTES', 1), ultra.UltraV6Writer(self.ordinary, workers=3) as writer:
            self.assertEqual(baseline, self.save(writer, progress, 'size-fallback'))

    def test_invalid_budget_before_publication(self):
        with ultra.UltraV6Writer(self.ordinary, workers=4) as writer:
            for value in (True, 0, -1, 1.5, writer.workers + 1):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    self.save(writer, checkpoint(0), 'invalid', workers=value)
            self.assertFalse((Path(self.root.name) / 'invalid').exists())

    def test_nonfinite_failure_and_reuse(self):
        bad = checkpoint(281)
        bad.state.rotation_bytes = bad.state.rotation_bytes[:-8] + array('d', [float('nan')]).tobytes()
        with ultra.UltraV6Writer(self.ordinary, workers=3) as writer:
            with self.assertRaises(ValueError):
                self.save(writer, bad, 'nonfinite')
            self.assertFalse((Path(self.root.name) / 'nonfinite/manifest.json').exists())
            self.save(writer, checkpoint(281), 'recovered')
        with self.assertRaises(ValueError):
            self.save(writer, checkpoint(0), 'closed')
        self.assertFalse((Path(self.root.name) / 'closed').exists())


if __name__ == '__main__':
    unittest.main()
