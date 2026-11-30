"""Focused binary64 comparison checks for the first-force oracle."""
from __future__ import annotations

import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from tyres.tools.compare_sport_case0_force_bracket import (
    ROOT, STATE_BYTES, STATE_COUNT, _packet_states, _scalar_summary,
    _vector_summary, _vectors, _recorder_script_hash, compare,
)
from tyres.tools.capture_rf2_sport_case0_force_bracket import (
    LABELS, PACKET_BYTES, PROFILE_BYTES, SIZES, digest, probe_record,
    validate_capture,
)

EXISTING = ROOT / "tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568"
TGM = Path("C:/Program Files (x86)/Steam/steamapps/common/rFactor 2/pTool/sp1.tgm")


class ForceComparisonTest(unittest.TestCase):
    def test_vector_comparison_distinguishes_negative_zero_and_first_axis(self):
        summary = _vector_summary(((0., 2., 3.), (4., 5., 6.)),
                                  ((-0., 2., 3.), (4., 7., 6.)))
        self.assertEqual(summary["exact_components"], 4)
        self.assertEqual(summary["exact_rows"], 0)
        self.assertEqual(summary["first_mismatch"],
                         {"node": 0, "axis": 0, "source": 0., "native": -0.})
        self.assertEqual(summary["max_abs"], 2.)

    def test_native_state_offsets_and_packet_bound(self):
        states = bytearray(STATE_BYTES)
        struct.pack_into("<3d", states, 0x00, 1., 2., 3.)
        struct.pack_into("<3d", states, 0x30, 4., 5., 6.)
        struct.pack_into("<3d", states, (STATE_COUNT - 1) * 0xB0 + 0x98,
                         7., 8., 9.)
        self.assertEqual(_vectors(bytes(states), 0x00)[0], (1., 2., 3.))
        self.assertEqual(_vectors(bytes(states), 0x30)[0], (4., 5., 6.))
        self.assertEqual(_vectors(bytes(states), 0x98)[-1], (7., 8., 9.))
        self.assertEqual(_scalar_summary((0., 1.), (-0., 1.))["exact"], 1)
        with self.assertRaisesRegex(ValueError, "packet size"):
            _packet_states(bytes(STATE_BYTES))

    @unittest.skipUnless(EXISTING.exists() and TGM.exists(),
                         "Retained Sport225 first-step fixture required")
    def test_full_comparator_wiring_on_synthetic_static_bracket(self):
        """Construct a valid stationary bracket; this is not a native force result."""
        before = json.loads((EXISTING / "before.json").read_text(encoding="utf-8"))
        first = (EXISTING / "case0_start.bin").read_bytes()
        early_meta = json.loads((EXISTING / "early-0-ranges.json").read_text())
        profile_row = next(row for row in early_meta["ranges"]
                           if row["label"] == "profile")
        early = (EXISTING / "early-0.bin").read_bytes()
        profile = early[profile_row["offset"]:
                        profile_row["offset"] + profile_row["size"]]
        self.assertEqual(len(profile), PROFILE_BYTES)
        header = bytearray(first[:0x2A0])
        struct.pack_into("<I", header, 4, 0)
        packet = (bytes(header) + first[0x2A0:] +
                  struct.pack("<d", before["total_mass"]) + profile)
        self.assertEqual(len(packet), PACKET_BYTES)
        qsa = int(before["qsa"], 16)
        state = struct.unpack_from("<Q", header, 0x150)[0]
        profile_address = struct.unpack_from("<Q", header, 0x100)[0]
        addresses = (qsa, int(before["loaded_image_base"], 16) + 0x4D1BFB0,
                     state, qsa + 0xA88, profile_address)
        ranges = []
        cursor = 0
        for label, size, address in zip(LABELS, SIZES, addresses):
            ranges.append({"label": label, "size": size, "offset": cursor,
                           "address": hex(address)})
            cursor += size
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            (folder / "before.json").write_text(json.dumps(before))
            for phase in ("pre", "post"):
                meta = {"kind": "force_stage", "phase": phase, "test_id": 0,
                        "counter": 0, "qsa": before["qsa"],
                        "controller": before["controller"],
                        "loaded_image_base": before["loaded_image_base"],
                        "thread": 1, "return_rva": "0x9a3ed6", "refresh": 1,
                        "total_bytes": len(packet), "sha256": digest(packet),
                        "state_begin": hex(state),
                        "profile_begin": hex(profile_address),
                        "pressure_low64": header[0x48:0x50].hex(),
                        "ranges": ranges}
                (folder / f"{phase}.bin").write_bytes(packet)
                (folder / f"{phase}-ranges.json").write_text(json.dumps(meta))
            (folder / "completion.json").write_text(json.dumps({
                "kind": "complete", "test_id": 0,
                "qsa": before["qsa"], "thread": 1}))
            observation = validate_capture(folder, before)
            (folder / "observation.json").write_text(json.dumps(observation))
            compact = probe_record(TGM)
            (folder / "manifest.json").write_text(json.dumps({
                "source_sha256": before["source_sha256"],
                "tgm_sha256": before["tgm_sha256"],
                "compact_lookup_sha256": digest(compact),
                "script_sha256": _recorder_script_hash(before, compact),
                "pre_sha256": digest(packet), "post_sha256": digest(packet)}))
            result = compare(folder, TGM)
            self.assertEqual(result["start"]["position"]["exact_components"],
                             STATE_COUNT * 3)
            self.assertEqual(result["start"]["precomputed_force"]["exact_rows"],
                             STATE_COUNT - 294)
            self.assertEqual(result["status"], "native_seeded_post_divergent")
            manifest = json.loads((folder / "manifest.json").read_text())
            manifest["script_sha256"] = "0" * 64
            (folder / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "script/compact provenance"):
                compare(folder, TGM)


if __name__ == "__main__":
    unittest.main()
