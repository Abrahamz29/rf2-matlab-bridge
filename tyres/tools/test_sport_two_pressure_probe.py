"""Source-record and native-gate checks for the two-pressure Sport probe."""
import unittest

from tyres.tools.build_sport225_two_pressure_legacy import (
    AXES, LEGACY_STRIDE, OUTPUT, SOURCE, SOURCE_INDICES, derive,
)
from tyres.tools.capture_rf2_sport_two_pressure_matrix import (
    COMPACT_SHA, EXE_SHA, NODES, RECORD_STRIDE, STATE_COUNT, TEST_ID,
    TGM_SHA, probe_records, two_pressure_script, validate_idle,
)
from tyres.tools.tgm_container_schema import native_bytes
from tyres.tools.tgm_lookup_extract import decode_lookup_data, parse_qsa_axes, parse_sections


class SportTwoPressureTests(unittest.TestCase):
    def test_two_original_records_and_axes(self):
        source = SOURCE.read_bytes()
        output, report = derive(source)
        self.assertEqual(output, OUTPUT.read_bytes())
        self.assertEqual(report["derived_sha256"], TGM_SHA)
        self.assertEqual(report["compact_lookup_sha256"], COMPACT_SHA)
        s = parse_sections(source.decode("utf-8-sig"))
        d = parse_sections(output.decode("utf-8-sig"))
        self.assertEqual(parse_qsa_axes(d["QuasiStaticAnalysis"]), AXES)
        original = native_bytes(decode_lookup_data(s["LookupData"])["payload"])
        derived = native_bytes(decode_lookup_data(d["LookupData"])["payload"])
        expected = b"".join(original[i*LEGACY_STRIDE:(i+1)*LEGACY_STRIDE]
                            for i in SOURCE_INDICES)
        self.assertEqual(derived, expected)
        self.assertEqual(len(probe_records(OUTPUT)), 2 * RECORD_STRIDE)

    def test_case9_hook_checks_both_axis_and_lookup_records(self):
        before = {"loaded_image_base": "0x10000000", "qsa": "0x20000000",
                  "controller": "0x30000000",
                  "profile": [{"outer": [0.3, 0.1, 0.01]} for _ in range(NODES)]}
        script = two_pressure_script(before, bytes(2 * RECORD_STRIDE))
        self.assertIn('"target_test_id": 9', script)
        self.assertIn('"expected_axis_vectors": [[160000.0, 234100.0], [353.15], [0.0]]', script)
        self.assertIn("Sport two-record lookup differs", script)
        self.assertIn("id!==cfg.target_test_id", script)
        self.assertEqual(TEST_ID, 9)

    def test_nonvirgin_scheduler_is_rejected(self):
        zero = {"previous_mean": 0.0, "previous_previous_mean": 0.0,
                "reference_mean": 0.0, "counter": 0, "stagnant_samples": 0}
        state = {"force": [0.0]*3, "velocity": [0.0]*3,
                 "previous_force": [0.0]*3}
        before = {"pid": 123, "source_sha256": EXE_SHA,
                  "tgm_sha256": TGM_SHA, "nodes": NODES, "layers": 2,
                  "sections": 122, "profile": [None]*NODES,
                  "step_counter": 0xffffffff,
                  "ui_flags": {"physics": 0, "automated": 0},
                  "automatic_scheduler": {"adaptive_history_stable": True,
                    "before": {"adaptive_history": zero.copy()},
                    "after": {"adaptive_history": zero.copy()}},
                  "states": [state]*STATE_COUNT}
        validate_idle(before, 123)
        before["automatic_scheduler"]["after"]["adaptive_history"]["counter"] = 4
        with self.assertRaisesRegex(ValueError, "adaptive history"):
            validate_idle(before, 123)


if __name__ == "__main__":
    unittest.main()
