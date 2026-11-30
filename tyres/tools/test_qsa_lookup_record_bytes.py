"""Real-container checks for typed LookupV2 record and grid packing."""
from __future__ import annotations

from pathlib import Path
import json
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tyres/tools")]

from tgm_container_schema import native_bytes
from tgm_container_writer import lookup_section
from tgm_lookup_extract import decode_lookup_v2, parse_sections
from capture_rf2_qsa_matrix import decode_packet, SOURCE_SHA
from capture_rf2_sport_combined_firststeps import decode_early
from capture_rf2_sport_qsa_matrix_probe import PROBE_SHA
from tyres.reconstruction.qsa_compliance import invert_compliance
from tyres.reconstruction.qsa_lookup_profile_direction import lookup_profile_from_solved_state
from tyres.reconstruction.qsa_native_crt_atan import atan2_table_branch, load_atan_table
from tyres.reconstruction.qsa_native_crt_trig import sin_cos
from tyres.reconstruction.qsa_observers import observe_ring
from tyres.reconstruction.qsa_preparation import _field
from tyres.reconstruction.tgm_input import load_tgm
from tyres.reconstruction.qsa_lookup_record_bytes import (
    assemble_lookup_header, lookup_payload, lookup_record_bytes,
)
from tyres.tools.audit_sport_case0_header0_8_from_state import audit as audit_baseline
from tyres.tools.audit_sport_case0_lookup_profile_direction import _positions


R1 = ROOT / "tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm"
R1_SHA256 = "df045992c91ef8b4a930b77081d1c87b0a857bf767910ddc573de2ada73655e1"
SPORT_CASE0 = ROOT / "tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568"
SPORT_CASE4 = ROOT / "tyres/output/reconstruction/sport225-onepoint-native-matrix-20261130"
SPORT_TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"
MODMODE_PE = Path(r"C:\Program Files (x86)\Steam\steamapps\common\rFactor 2\Bin64\rFactor2 Mod Mode.exe")


def _span(meta, raw, label):
    rows = [row for row in meta["ranges"] if row["label"] == label]
    if len(rows) != 1:
        raise ValueError("One native packet range required: " + label)
    row = rows[0]
    return raw[row["offset"]:row["offset"] + row["size"]]


class LookupRecordBytesTest(unittest.TestCase):
    @unittest.skipUnless(R1.is_file(), "Retained R1 TGM unavailable")
    def test_r1_sixty_typed_records_roundtrip_through_writer(self):
        import hashlib
        self.assertEqual(hashlib.sha256(R1.read_bytes()).hexdigest(), R1_SHA256)
        original = decode_lookup_v2(parse_sections(R1.read_text(encoding="utf-8"))["LookupV2"])
        raw = native_bytes(original["payload"])
        self.assertEqual(len(raw), 60 * (24 + 4 * 69) * 8)
        stride = (24 + 4 * 69) * 8
        records = []
        for i in range(60):
            words = struct.unpack_from("<300d", raw, i * stride)
            records.append((words[:24], words[24:]))
            self.assertEqual(lookup_record_bytes(*records[-1], nodes=69),
                             raw[i * stride:(i + 1) * stride])
        packed = lookup_payload(records, nodes=69, axis_counts=(5, 3, 4))
        self.assertEqual(packed, raw)
        section = lookup_section(packed, nodes=69, axis_counts=(5, 3, 4))
        decoded = decode_lookup_v2(parse_sections(section)["LookupV2"])
        self.assertEqual(native_bytes(decoded["payload"]), raw)
        self.assertEqual(decoded["checksum"], original["checksum"])

    def test_rejects_incomplete_grid_and_profile(self):
        header = (0.0,) * 24
        profile = (0.0,) * 8
        with self.assertRaises(ValueError):
            lookup_record_bytes(header, profile[:-1], nodes=2)
        with self.assertRaises(ValueError):
            lookup_payload([(header, profile)], nodes=2, axis_counts=(1, 1, 2))
        with self.assertRaises(ValueError):
            lookup_record_bytes(header[:-1] + (float("nan"),), profile, nodes=2)
        with self.assertRaises(ValueError):
            assemble_lookup_header(header[:9], header[9:11], header[12:])

    @unittest.skipUnless(SPORT_CASE0.is_dir() and SPORT_CASE4.is_dir() and
                         SPORT_TGM.is_file() and MODMODE_PE.is_file(),
                         "Retained Sport225 packets or source-hashed ModMode PE unavailable")
    def test_sport_full_record_from_bounded_native_state_and_matrix(self):
        """217 computed words plus three native Patch words reproduce 1,760 bytes."""
        import hashlib
        self.assertEqual(hashlib.sha256(SPORT_TGM.read_bytes()).hexdigest(), PROBE_SHA)
        zero_before = json.loads((SPORT_CASE0 / "before.json").read_bytes())
        four_before = json.loads((SPORT_CASE4 / "before.json").read_bytes())
        for before in (zero_before, four_before):
            self.assertEqual((before["source_sha256"], before["tgm_sha256"],
                              before["nodes"], before["layers"], before["sections"]),
                             (SOURCE_SHA, PROBE_SHA, 49, 2, 122))
        self.assertEqual(zero_before["profile"], four_before["profile"])
        zero_meta = json.loads((SPORT_CASE0 / "early-0-ranges.json").read_bytes())
        four_meta = json.loads((SPORT_CASE4 / "matrix-ranges.json").read_bytes())
        zero_raw = (SPORT_CASE0 / "early-0.bin").read_bytes()
        four_raw = (SPORT_CASE4 / "matrix.bin").read_bytes()
        zero_observed = decode_early(zero_meta, zero_raw, zero_before, 0)
        four_observed = decode_packet(four_meta, four_raw, four_before)
        zero_manifest = json.loads((SPORT_CASE0 / "manifest.json").read_bytes())
        four_manifest = json.loads((SPORT_CASE4 / "manifest.json").read_bytes())
        self.assertEqual(zero_manifest["early_sha256"]["0"],
                         zero_observed["packet_sha256"])
        self.assertEqual(four_manifest["observation"]["raw_sha256"],
                         four_observed["raw_sha256"])

        zero_qsa = _span(zero_meta, zero_raw, "qsa_matrix_header")
        four_qsa = _span(four_meta, four_raw, "qsa_matrix_header")
        for offset in (0x48, 0x60, 0x68):
            self.assertEqual(zero_qsa[offset:offset + 8], four_qsa[offset:offset + 8])
        zero_record = _span(zero_meta, zero_raw, "lookup_record")
        four_record = _span(four_meta, four_raw, "lookup_record")
        self.assertEqual(len(zero_record), 1760)
        self.assertEqual(len(four_record), 1760)
        self.assertEqual(zero_record[:9 * 8], four_record[:9 * 8])
        self.assertEqual(zero_record[24 * 8:], four_record[24 * 8:])

        baseline = audit_baseline(SPORT_CASE0, SPORT_TGM)
        self.assertEqual(baseline["exact_words"], 8)
        baseline_0_8 = list(baseline["calculated"])
        states = _span(zero_meta, zero_raw, "states")
        positions = _positions(states)
        geometry = zero_before["profile"]
        model = load_tgm(SPORT_TGM).require_valid()
        factors = tuple(_field(node, "RingAndRim")[0] for node in model.nodes)
        masses = tuple(struct.unpack_from("<d", states, i * 0xb0 + 0x48)[0]
                       for i in range(len(positions)))
        atan_table = load_atan_table(MODMODE_PE)
        self.assertEqual(atan_table.pe_sha256, SOURCE_SHA)
        # Explicit observer callbacks reproduce the native header word without
        # mutating process-global math functions.
        ring = observe_ring(
            positions, masses, factors,
            tuple(tuple(row["inner"]) for row in geometry),
            tuple(tuple(row["outer"][:2]) for row in geometry),
            section_count=122, layer_count=2,
            atan2_fn=lambda y, x: atan2_table_branch(y, x, atan_table),
            sin_cos_fn=sin_cos)
        baseline_0_8[4] = ring.rotation[0]
        self.assertEqual(struct.pack("<d", baseline_0_8[4]), zero_record[4 * 8:5 * 8])
        profile = lookup_profile_from_solved_state(
            positions,
            tuple(tuple(row["inner"][:2]) for row in geometry),
            tuple(tuple(row["outer"][:2]) for row in geometry),
            section_count=122, layer_count=2)
        matrix = struct.unpack_from("<36d", four_qsa, 0x2b8)
        inverted = invert_compliance([matrix[i * 6:(i + 1) * 6] for i in range(6)])
        self.assertEqual(inverted["status"], "solved")
        # Header 9..11 are explicitly native supplied Patch-volume values.
        volume_9_11 = struct.unpack_from("<3d", four_record, 9 * 8)
        header = assemble_lookup_header(baseline_0_8, volume_9_11,
                                        inverted["header12_23"])
        produced = lookup_record_bytes(header, profile, nodes=49)
        self.assertEqual(produced, four_record)


if __name__ == "__main__":
    unittest.main()
