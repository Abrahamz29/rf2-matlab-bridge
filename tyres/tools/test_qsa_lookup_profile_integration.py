"""Native solved-state parity for the integrated Case-0 profile producer."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
import struct
from types import SimpleNamespace
import unittest

from tyres.reconstruction.qsa_lookup_profile_direction import (
    lookup_profile_from_solved_state,
)
from tyres.tools.audit_sport_case0_lookup_profile_direction import (
    PROFILE_COUNT, RECORD_DOUBLES, SECTIONS, LAYERS,
    _positions, _range, audit,
)
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline
from tyres.reconstruction.tgm_input import load_tgm


ROOT = Path(__file__).resolve().parents[2]
CAPTURE = ROOT / "tyres/output/reconstruction/sport225-case0-firststeps-combined-20261130-pid46568"
TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"


@dataclass(frozen=True)
class _Completion:
    complete: bool = True


class IntegratedProfileTest(unittest.TestCase):
    @unittest.skipUnless(CAPTURE.is_dir() and TGM.is_file(),
                         "Retained Sport225 native state/TGM unavailable")
    def test_native_case0_state_packs_all_196_lookup_words(self):
        # The existing audit verifies packet hashes, TGM identity and mesh
        # neighbor topology before this test interprets native doubles.
        checked = audit(CAPTURE, TGM)
        self.assertEqual(checked["native_state_to_record"]["field_exact"],
                         [PROFILE_COUNT] * 4)
        before = json.loads((CAPTURE / "before.json").read_bytes())
        meta = json.loads((CAPTURE / "early-0-ranges.json").read_bytes())
        raw = (CAPTURE / "early-0.bin").read_bytes()
        states = _range(meta, "states")
        record = _range(meta, "lookup_record")
        positions = _positions(raw[states["offset"]:states["offset"] + states["size"]])
        stored = struct.unpack_from(f"<{RECORD_DOUBLES}d", raw, record["offset"])
        profile = tuple(before["profile"])
        calculated = lookup_profile_from_solved_state(
            positions,
            tuple(tuple(row["inner"][:2]) for row in profile),
            tuple(tuple(row["outer"][:2]) for row in profile),
            section_count=SECTIONS, layer_count=LAYERS)
        self.assertEqual(len(calculated), 4 * PROFILE_COUNT)
        self.assertEqual(struct.pack(f"<{len(calculated)}d", *calculated),
                         struct.pack(f"<{len(calculated)}d", *stored[24:]))

        masses = tuple(struct.unpack_from("<d", raw,
                           states["offset"] + i * 0xb0 + 0x48)[0]
                       for i in range(len(positions)))
        qsa = _range(meta, "qsa_matrix_header")
        rim_volume = struct.unpack_from("<d", raw, qsa["offset"] + 0x120)[0]
        pipeline = SimpleNamespace(
            model=load_tgm(TGM).require_valid(),
            state=SimpleNamespace(positions=positions, masses=masses),
            prepared=SimpleNamespace(
                assembly_inputs={"inner_geometry": tuple(tuple(row["inner"][:2])
                                                          for row in profile),
                                 "outer_geometry": tuple(tuple(row["outer"][:2])
                                                          for row in profile),
                                 "sections": SECTIONS, "layers": LAYERS},
                gas=SimpleNamespace(rim_volume=rim_volume)),
            last_completion=_Completion())
        emitted = StructuralPipeline.observe(pipeline, 0)["lookup_profile_f64"]
        self.assertEqual(struct.pack(f"<{len(emitted)}d", *emitted),
                         struct.pack(f"<{len(emitted)}d", *stored[24:]))


if __name__ == "__main__":
    unittest.main()
