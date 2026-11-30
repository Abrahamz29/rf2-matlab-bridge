"""Bounded Sport225 midpoint PatchR -> LookupV2 volume-header candidate.

The PatchR coefficients are reconstructed from observed contact tests. Only
R[0] has a retained final native comparison; header 9..11 are candidates.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from audit_native_qsa_matrix import audit_capture
from audit_sport_patch_r_candidate_crossrun import audit as audit_patch_r


MATRIX = ROOT / "tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130"


def audit(matrix_dir: Path = MATRIX) -> dict:
    patch = audit_patch_r()
    matrix = audit_capture(matrix_dir)
    if matrix["status"] != "solved" or matrix["grid_index"] != 0:
        raise ValueError("Expected Sport225 one-point solved matrix packet")
    manifest = json.loads((matrix_dir / "manifest.json").read_text(encoding="utf-8"))
    ranges = json.loads((matrix_dir / "matrix-ranges.json").read_text(encoding="utf-8"))
    packet = (matrix_dir / "matrix.bin").read_bytes()
    if (hashlib.sha256(packet).hexdigest() != ranges["sha256"] or
            manifest.get("observation", {}).get("raw_sha256") != ranges["sha256"]):
        raise ValueError("Matrix range/manifest/packet identity mismatch")
    if (patch["source_executable_sha256"] != manifest.get("source_sha256") or
            patch["source_tgm_sha256"] != manifest.get("tgm_sha256")):
        raise ValueError("Patch and matrix executable/TGM identities differ")
    record = next(row for row in ranges["ranges"] if row["label"] == "lookup_record")
    header = struct.unpack_from("<24d", packet, record["offset"])
    mid = patch["candidate_r16"]
    # Current source 99f260.c:1532..1603 selects a case on each axis. At the
    # exact MID coordinate, every admitted contribution has zero numerator.
    # Its final operation order is scale=h8/R10; h9..11=R11..13*scale.
    if (tuple(mid[2:5]) != (234100.0, 353.15, 0.0) or
            header[9:12] != (0.0, 0.0, 0.0) or mid[10] <= 0.0):
        raise ValueError("Expected MID axes, pre-Patch header and positive constant")
    scale = header[8] / mid[10]
    candidate = tuple(mid[i] * scale for i in (11, 12, 13))
    return {
        "matrix_packet_sha256": ranges["sha256"],
        "patch_raw_manifest_sha256": patch["raw_manifest_sha256"],
        "patch_processed_manifest_sha256": patch["processed_manifest_sha256"],
        "mid_axes": tuple(mid[2:5]),
        "native_pre_patch_header8": header[8],
        "native_pre_patch_header9_11": header[9:12],
        "source_candidate_mid_patch_r10_13": mid[10:14],
        "source_candidate_header9_11": candidate,
        "observed_native_final_patch_r_fields": patch["observed_final_r_fields"],
        "scope": "Midpoint source candidate from observed tests and native Case0 header8; no native final R[10..13] or final LookupV2 header9..11 parity",
    }


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, allow_nan=False))
