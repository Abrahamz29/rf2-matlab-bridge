"""Check the selected midpoint plan and a retained same-call counter-32 pair."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest

from tyres.tools.capture_rf2_sport_case5_midpoints import COUNTERS, PHASES, validate_pair

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = (ROOT / "tyres/output/reconstruction" /
           "sport225-case0-firststeps-combined-20261130-pid46568")


class MidpointProtocolTest(unittest.TestCase):
    def test_counter_and_phase_order(self):
        self.assertEqual(COUNTERS, (32, 33, 64, 128, 256, 511, 512))
        self.assertEqual(PHASES[0:2], ("counter32_exit", "counter32_scheduled"))
        self.assertEqual(PHASES[-2:], ("counter512_exit", "counter512_scheduled"))
        self.assertEqual(len(PHASES), 14)

    def test_continuing_case5_return_does_not_abort_capture(self):
        script = (ROOT / "tyres/tools/capture_rf2_sport_case5_midpoints.js").read_text(
            encoding="utf-8")
        caller = script.split("Interceptor.attach(base.add(0x99f260)", 1)[1].split(
            "Interceptor.attach(base.add(0x9a3cd0)", 1)[0]
        self.assertLess(caller.index("if((ret.toUInt32()&0xff)!==1)return"),
                        caller.index("Case-5 succeeded before target counter"))
        step = script.split("Interceptor.attach(base.add(0x9a3cd0)", 1)[1]
        self.assertLess(step.index("packet(prior,'scheduled')"),
                        step.index("if(ordinal===last+1)"))
        self.assertLess(step.index("if(ordinal===last+1)"),
                        step.index("this.selected=true"))

    @unittest.skipUnless((FIXTURE / "counter32_exit.bin").exists(),
                         "Retained same-invocation Sport225 packet required")
    def test_retained_counter32_pair_and_tamper(self):
        before = json.loads((FIXTURE / "before.json").read_text(encoding="utf-8"))
        pair = validate_pair(FIXTURE, before, 32)
        self.assertEqual(pair["counter"], 32)
        self.assertEqual(pair["phases"][0]["states_sha256"],
                         pair["phases"][1]["states_sha256"])
        for row in pair["phases"]:
            self.assertEqual(set(row["vectors_sha256"]),
                             {"current_force", "velocity", "position", "previous_force"})
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("counter32_exit", "counter32_scheduled"):
                for extension in (".bin", "-ranges.json"):
                    shutil.copy2(FIXTURE / f"{name}{extension}", folder)
            raw_path = folder / "counter32_scheduled.bin"
            raw = bytearray(raw_path.read_bytes())
            raw[0x2d0+0x98] ^= 1
            raw_path.write_bytes(raw)
            with self.assertRaises(ValueError):
                validate_pair(folder, before, 32)


if __name__ == "__main__":
    unittest.main()
