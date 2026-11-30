"""Static gates for the one-point R1 diagnostic TGM derivation."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.tgm_input import load_tgm
from tyres.tools.build_qsa_matrix_probe import SOURCE_SHA, derive, sha
from tyres.tools.tgm_lookup_extract import parse_qsa_axes, parse_sections


SOURCE = (Path(__file__).resolve().parents[1] / "cache" / "tgm" /
          "BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm")


class MatrixProbeTests(unittest.TestCase):
    def test_exact_source_and_one_point(self):
        if not SOURCE.exists():
            self.skipTest("Ignored exact source is unavailable")
        raw = SOURCE.read_bytes()
        self.assertEqual(sha(raw), SOURCE_SHA)
        candidate, report = derive(raw)
        self.assertEqual(sha(candidate), report["derived_sha256"])
        original = parse_sections(raw.decode("utf-8"))
        reduced = parse_sections(candidate.decode("utf-8"))
        self.assertEqual(parse_qsa_axes(reduced["QuasiStaticAnalysis"]),
                         {"GaugePressure": [210000.0],
                          "CarcassTemperature": [348.15],
                          "RotationSquared": [0.0]})
        self.assertEqual(reduced["Realtime"], original["Realtime"])
        self.assertEqual(reduced["Node"], original["Node"])
        self.assertNotIn("LookupV2", reduced)
        self.assertNotIn("PatchV1", reduced)
        self.assertEqual(report["structural_test_ids"], [0, 1, 2, 3, 4])
        with TemporaryDirectory() as directory:
            diagnostic = Path(directory) / "probe.tgm"
            diagnostic.write_bytes(candidate)
            original_state = initialize_source(load_tgm(SOURCE), temperature=348.15)
            probe_state = initialize_source(load_tgm(diagnostic), temperature=348.15)
            for field in ("positions", "masses", "profiles"):
                self.assertEqual(probe_state[field], original_state[field])

    def test_rejects_nonmatching_source(self):
        with self.assertRaises(ValueError):
            derive(b"[QuasiStaticAnalysis]\n")


if __name__ == "__main__":
    unittest.main()
