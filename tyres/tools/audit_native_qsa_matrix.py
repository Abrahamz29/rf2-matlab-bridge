"""Check the algebraic C -> inverse -> Lookup12 boundary in a native capture.

This audits a completed matrix observation, not the five preceding structural
equilibria. The capture tool already binds that observation to a raw packet.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.qsa_compliance import invert_compliance


def audit_capture(directory: Path) -> dict:
    observation = json.loads((directory / "observation.json").read_text(encoding="utf-8"))
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    raw = (directory / "matrix.bin").read_bytes()
    raw_sha = hashlib.sha256(raw).hexdigest()
    if manifest.get("observation") != observation or observation.get("raw_sha256") != raw_sha:
        raise ValueError("Manifest/observation/raw packet identity mismatch")
    if observation.get("test_id", -1) % 5 != 4 or observation.get("scope") != "Completed native case-4 onLeave; one matrix/record/state epoch":
        raise ValueError("Expected completed native case-4 observation")
    flat = observation.get("matrix_row_major")
    stored = observation.get("stored_inverse12")
    if not isinstance(flat, list) or len(flat) != 36 or not isinstance(stored, list) or len(stored) != 12:
        raise ValueError("Matrix and stored inverse dimensions")
    if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in (*flat, *stored)):
        raise ValueError("Non-finite matrix or inverse header")
    matrix = [flat[i:i + 6] for i in range(0, 36, 6)]
    solved = invert_compliance(matrix)
    if solved["status"] != "solved":
        return {"status": "singular", "failed_column": solved["failed_column"],
                "raw_sha256": raw_sha, "test_id": observation["test_id"],
                "limitation": "Native unsuccessful-column storage is unknown"}
    expected = solved["header12_23"]
    errors = [a - b for a, b in zip(expected, stored)]
    scales = [max(1.0, abs(a), abs(b)) for a, b in zip(expected, stored)]
    normalized = [abs(error) / scale for error, scale in zip(errors, scales)]
    return {"status": "solved", "raw_sha256": raw_sha, "test_id": observation["test_id"],
            "grid_index": observation["grid_index"],
            "max_absolute_header_error": max(map(abs, errors)),
            "max_scaled_header_error": max(normalized),
            "header_differences": errors,
            "identity_residual": solved["diagnostic_max_identity_residual"],
            "limitation": "Algebraic same-record check; does not verify QSA equilibrium or native solver operation order"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture_directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit_capture(args.capture_directory), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
