"""Sport225 QSA mass sum against the recorded native TotalMass."""
import hashlib
from pathlib import Path
import struct
import unittest

from tyres.reconstruction.qsa_convergence import native_total_mass
from tyres.reconstruction.qsa_source_init import initialize_source
from tyres.reconstruction.tgm_input import load_tgm


ROOT = Path(__file__).resolve().parents[2]
TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"
TGM_SHA256 = "eb5aebde5123541c0ff8765c2eb70e45a39962e6d4732af2f6d22fbf596e7506"
NATIVE_TOTAL_MASS = 11.311250722447982


class SportTotalMassOrderTests(unittest.TestCase):
    def test_tgm_masses_reproduce_native_cached_total(self):
        self.assertEqual(hashlib.sha256(TGM.read_bytes()).hexdigest(), TGM_SHA256)
        model = load_tgm(TGM).require_valid()
        masses = initialize_source(model, temperature=353.15)["masses"]
        self.assertEqual(len(masses), 11956)
        native_bits = struct.pack("<d", NATIVE_TOTAL_MASS)
        self.assertEqual(struct.pack("<d", native_total_mass(masses)), native_bits)
        self.assertNotEqual(struct.pack("<d", sum(masses)), native_bits)


if __name__ == "__main__":
    unittest.main()
