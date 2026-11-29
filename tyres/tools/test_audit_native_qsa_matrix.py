"""An algebraic audit must distinguish a valid inverse from a wrong header."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tyres.reconstruction.qsa_compliance import invert_compliance
from tyres.tools.audit_native_qsa_matrix import audit_capture


def write_capture(directory: Path, *, wrong_header: bool = False) -> None:
    matrix = [
        [2, 0, 0, 0.25, 0, 0],
        [0, 3, 0.2, 0, 0.1, 0.3],
        [0, -0.2, 3, 0, -0.3, 0.1],
        [0.4, 0, 0, 4, 0, 0],
        [0, 0.2, 0.1, 0, 5, 0.2],
        [0, -0.1, 0.2, 0, -0.2, 5],
    ]
    header = invert_compliance(matrix)["header12_23"]
    if wrong_header:
        header[4] += 0.01
    raw = b"synthetic captured packet"
    import hashlib
    observation = {"test_id": 4, "grid_index": 0,
                   "scope": "Completed native case-4 onLeave; one matrix/record/state epoch",
                   "matrix_row_major": [x for row in matrix for x in row],
                   "stored_inverse12": header,
                   "raw_sha256": hashlib.sha256(raw).hexdigest()}
    (directory / "matrix.bin").write_bytes(raw)
    (directory / "observation.json").write_text(json.dumps(observation), encoding="utf-8")
    (directory / "manifest.json").write_text(json.dumps({"observation": observation}), encoding="utf-8")


class MatrixAuditTests(unittest.TestCase):
    def test_nontrivial_coupled_matrix_and_wrong_stored_field(self):
        with TemporaryDirectory() as name:
            directory = Path(name)
            write_capture(directory)
            correct = audit_capture(directory)
            self.assertLess(correct["max_scaled_header_error"], 1e-14)
            write_capture(directory, wrong_header=True)
            wrong = audit_capture(directory)
            self.assertGreater(wrong["max_scaled_header_error"], 0.001)
            self.assertGreater(wrong["max_absolute_header_error"], 0.009)

    def test_raw_packet_mutation_rejected(self):
        with TemporaryDirectory() as name:
            directory = Path(name)
            write_capture(directory)
            (directory / "matrix.bin").write_bytes(b"altered")
            with self.assertRaisesRegex(ValueError, "identity mismatch"):
                audit_capture(directory)


if __name__ == "__main__":
    unittest.main()
