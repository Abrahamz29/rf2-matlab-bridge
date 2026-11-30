"""Identity and compact-legacy gates for the separate Sport matrix probe."""
from pathlib import Path
import unittest

from tyres.tools.capture_rf2_sport_qsa_matrix_probe import (
    AXES, COMPACT_STRIDE, NODES, OUTPUT, PROBE_SHA, SOURCE,
    config, probe_record, sport_script, validate_idle,
)
from tyres.tools.capture_rf2_qsa_matrix import digest


class SportMatrixProbeTests(unittest.TestCase):
    def test_source_and_compact_record_are_exact(self):
        if not SOURCE.exists() or not OUTPUT.exists():
            self.skipTest("Sport225 source and diagnostic are not available")
        record = probe_record(OUTPUT)
        self.assertEqual(digest(OUTPUT.read_bytes()), PROBE_SHA)
        self.assertEqual(len(record), COMPACT_STRIDE)
        with self.assertRaisesRegex(ValueError, "Exact Sport225"):
            probe_record(SOURCE)

    def test_live_config_and_hook_reject_wrong_axis_or_lookup(self):
        profile = [{"outer": [0.3, 0.1, 0.01]} for _ in range(NODES)]
        before = {"loaded_image_base": "0x10000000", "qsa": "0x20000000",
                  "controller": "0x30000000", "profile": profile}
        compact = bytes(COMPACT_STRIDE)
        cfg = config(before, compact)
        self.assertEqual(cfg["expected_axes"], [234100.0, 353.15, 0.0])
        self.assertEqual(cfg["structural_test_limit"], 5)
        script = sport_script(before, compact)
        self.assertIn("Sport legacy lookup differs from selected source record", script)
        self.assertIn("if(id%5!==4||id>=cfg.structural_test_limit)return;", script)

    def test_virgin_sport_state_gate(self):
        before = {"pid": 123, "source_sha256": "0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460",
                  "tgm_sha256": PROBE_SHA, "nodes": 49, "layers": 2,
                  "sections": 122, "profile": [None] * NODES,
                  "step_counter": 0xffffffff,
                  "ui_flags": {"physics": 0, "automated": 0},
                  "automatic_scheduler": {"adaptive_history_stable": True,
                    "before": {"adaptive_history": {"counter": 0}}},
                  "states": [{"force": [0.0]*3, "velocity": [0.0]*3,
                              "previous_force": [0.0]*3}] * (49*2*122)}
        validate_idle(before, 123)
        before["states"][0]["force"][0] = 1.0
        with self.assertRaisesRegex(ValueError, "virgin state"):
            validate_idle(before, 123)


if __name__ == "__main__":
    unittest.main()
