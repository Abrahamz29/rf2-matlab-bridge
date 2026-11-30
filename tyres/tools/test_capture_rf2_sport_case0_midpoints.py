"""Bounded recorder checks using retained same-call Case-0 counter-3 packets."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from tyres.tools.capture_rf2_sport_case0_midpoints import COUNTERS, PHASES, validate_pair
from tyres.tools.compare_sport_case0_midpoints import replay


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = (ROOT / "tyres/output/reconstruction" /
           "sport225-case0-firststeps-combined-20261130-pid46568")


class Case0MidpointProtocolTests(unittest.TestCase):
    def test_selected_bounds_and_hook_mode(self):
        self.assertEqual(COUNTERS, (3, 4, 5, 7, 15, 16, 17, 31, 32, 33, 63, 64, 65))
        self.assertEqual(PHASES[0], "counter3_exit")
        self.assertEqual(PHASES[-1], "counter65_scheduled")
        source = (ROOT / "tyres/tools/capture_rf2_sport_case0_midpoints.js").read_text(
            encoding="utf-8")
        self.assertIn("args[1].toUInt32()===0", source)
        self.assertIn("args[1].toUInt32()!==1", source)
        self.assertIn("qsa.readU8()!==1", source)
        self.assertIn("ordinal===last+1", source)
        bridge = (ROOT / "tyres/tools/capture_rf2_sport_case0_midpoints_bridge.mjs").read_text(
            encoding="utf-8")
        self.assertIn("p.test_id!==0", bridge)
        self.assertIn("p.steps_seen!==66", bridge)

    @unittest.skipUnless((FIXTURE / "case0_counter3_exit.bin").exists(),
                         "Retained native Case-0 counter-3 pair required")
    def test_retained_pair_and_tamper(self):
        before = json.loads((FIXTURE / "before.json").read_text(encoding="utf-8"))
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            for phase in ("exit", "scheduled"):
                old = f"case0_counter3_{phase}"
                new = f"counter3_{phase}"
                shutil.copy2(FIXTURE / f"{old}.bin", folder / f"{new}.bin")
                meta = json.loads((FIXTURE / f"{old}-ranges.json").read_text(
                    encoding="utf-8"))
                meta.update(kind="case0_midpoint", phase=new)
                (folder / f"{new}-ranges.json").write_text(json.dumps(meta),
                                                           encoding="utf-8")
            pair = validate_pair(folder, before, 3)
            self.assertEqual(pair["phases"][0]["states_sha256"],
                             pair["phases"][1]["states_sha256"])
            self.assertEqual(pair["phases"][1]["scheduler"]["counter"], 4)
            self.assertEqual(len(pair["phases"][0]["vectors_sha256"]), 4)
            path = folder / "counter3_scheduled.bin"
            raw = bytearray(path.read_bytes())
            raw[0x2D0 + 0x30] ^= 1
            path.write_bytes(raw)
            with self.assertRaises(ValueError):
                validate_pair(folder, before, 3)

    @unittest.skipUnless((FIXTURE / "case0_counter3_exit.bin").exists(),
                         "Retained native Case-0 counter-3 pair required")
    def test_source_replay_is_exact_at_retained_counter3(self):
        before = json.loads((FIXTURE / "before.json").read_text(encoding="utf-8"))
        packets = {f"counter3_{phase}":
                   (FIXTURE / f"case0_counter3_{phase}.bin").read_bytes()
                   for phase in ("exit", "scheduled")}
        tgm = ROOT / "tyres/scenarios/qsa_matrix_validation/sport225_onepoint_legacy.tgm"
        result = replay(before, tgm, packets, counters=(3,))
        self.assertEqual(result["status"], "exact")
        self.assertIsNone(result["first_divergent_phase"])


if __name__ == "__main__":
    unittest.main()
