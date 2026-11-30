"""Integration check: resumed Sport225 state equals uninterrupted state."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from tyres.tools.compare_sport_case5_start_to512 import compare
from tyres.tools.qsa_replay_checkpoint import (ACTIVE_QSA_ROOTS, ACTIVE_TOOLS,
                                               active_source_paths, source_digest)

ROOT = Path(__file__).resolve().parents[2]
START = ROOT / "tyres/output/reconstruction/sport225-patch-step-20261130-41896"
TARGET = ROOT / "tyres/output/reconstruction/sport225-step512-rotation-20261130-30684"
TGM = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"
DLL = ROOT / "tyres/output/reconstruction/native/rf2_bulk.dll"
PROOF = ROOT / "tyres/output/reconstruction/sport225-native-bulk-parity-20261130.json"


class SourceDigestScopeTest(unittest.TestCase):
    def test_real_qsa_closure_excludes_runtime_contact_module(self):
        paths = active_source_paths(ROOT)
        self.assertIn(ROOT / "tyres/reconstruction/qsa_step.py", paths)
        self.assertIn(ROOT / "tyres/reconstruction/qsa_native_crt_trig.py", paths)
        self.assertIn(ROOT / "tyres/tools/build_tyre_database.py", paths)
        self.assertNotIn(ROOT / "tyres/reconstruction/runtime_friction.py", paths)

    def test_transitive_qsa_change_invalidates_unrelated_runtime_does_not(self):
        with tempfile.TemporaryDirectory(prefix="rf2-qsa-fingerprint-") as temp:
            root = Path(temp)
            recon = root / "tyres/reconstruction"
            tools = root / "tyres/tools"
            recon.mkdir(parents=True)
            tools.mkdir(parents=True)
            for name in ACTIVE_QSA_ROOTS:
                (recon / (name + ".py")).write_text("VALUE = 1\n", encoding="utf-8")
            for name in ACTIVE_TOOLS:
                (tools / name).write_text("VALUE = 1\n", encoding="utf-8")
            (recon / "qsa_source_state.py").write_text(
                "from .qsa_geometry import geometry_from_tgm\n", encoding="utf-8")
            geometry = recon / "qsa_geometry.py"
            geometry.write_text("VALUE = 1\n", encoding="utf-8")
            unrelated = recon / "runtime_friction.py"
            unrelated.write_text("VALUE = 1\n", encoding="utf-8")
            paths = active_source_paths(root)
            self.assertIn(geometry, paths)
            self.assertNotIn(unrelated, paths)
            baseline = source_digest(root)
            unrelated.write_text("VALUE = 2\n", encoding="utf-8")
            self.assertEqual(source_digest(root), baseline)
            geometry.write_text("VALUE = 2\n", encoding="utf-8")
            self.assertNotEqual(source_digest(root), baseline)
            changed = source_digest(root)
            (tools / "build_tyre_database.py").write_text("VALUE = 2\n", encoding="utf-8")
            self.assertNotEqual(source_digest(root), changed)


@unittest.skipUnless(all(p.exists() for p in (START, TARGET, TGM, DLL, PROOF)),
                     "Verified Sport225 native fixtures required")
class ReplayCheckpointTest(unittest.TestCase):
    def test_split_four_steps_equals_uninterrupted_payload(self):
        with tempfile.TemporaryDirectory(prefix="rf2-qsa-checkpoint-") as temp:
            base = Path(temp)
            common = dict(deadline_seconds=300., bulk_helper=DLL, parity_report=PROOF)
            full = compare(START, TARGET, TGM, max_steps=4,
                           checkpoint_out=base / "full", checkpoint_at=3, **common)
            split = compare(START, TARGET, TGM, max_steps=2,
                            checkpoint_out=base / "split", checkpoint_at=1, **common)
            resumed = compare(START, TARGET, TGM, max_steps=4,
                              resume_from=base / "split",
                              checkpoint_out=base / "resumed", checkpoint_at=3, **common)
            self.assertEqual((full["last_replayed_counter"], split["last_replayed_counter"],
                              resumed["last_replayed_counter"]), (3, 1, 3))
            self.assertEqual(full["first_force"], resumed["first_force"])
            self.assertEqual((base / "full/payload.bin").read_bytes(),
                             (base / "resumed/payload.bin").read_bytes())
            self.assertEqual(full["checkpoint_saved"]["payload_sha256"],
                             resumed["checkpoint_saved"]["payload_sha256"])
            # Corruption must fail before any subsequent solver work.
            payload = base / "split/payload.bin"
            raw = bytearray(payload.read_bytes())
            raw[-1] ^= 1
            payload.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "hash differs"):
                compare(START, TARGET, TGM, max_steps=4,
                        resume_from=base / "split", **common)


if __name__ == "__main__":
    unittest.main()
