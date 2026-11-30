"""Original-grid source and final case-144 recorder gates."""
import unittest

from tyres.tools.capture_rf2_sport_full_grid_matrix import (
    AXES, COMPACT_SHA, GRID_INDEX, NODES, RECORD_STRIDE, SOURCE,
    SOURCE_SHA, STRUCTURAL_TEST_LIMIT, TARGET_INPUT_SHA, TEST_ID,
    full_grid_script, source_lookup,
)
from tyres.tools.capture_rf2_qsa_matrix import digest


class SportFullGridTests(unittest.TestCase):
    def test_original_grid_lookup_and_target_record(self):
        self.assertEqual(digest(SOURCE.read_bytes()), SOURCE_SHA)
        compact = source_lookup(SOURCE)
        self.assertEqual(len(compact), 60 * RECORD_STRIDE)
        self.assertEqual(digest(compact), COMPACT_SHA)
        self.assertEqual(digest(compact[GRID_INDEX*RECORD_STRIDE:(GRID_INDEX+1)*RECORD_STRIDE]),
                         TARGET_INPUT_SHA)
        self.assertEqual(GRID_INDEX, (2 * 3 + 1) * 4)
        self.assertEqual(TEST_ID, 144)
        self.assertEqual(STRUCTURAL_TEST_LIMIT, 300)

    def test_hook_targets_only_case144_and_full_axes(self):
        before = {"loaded_image_base": "0x10000000", "qsa": "0x20000000",
                  "controller": "0x30000000",
                  "profile": [{"outer": [0.3, 0.1, 0.01]} for _ in range(NODES)]}
        script = full_grid_script(before, bytes(60 * RECORD_STRIDE))
        self.assertIn('"target_test_id": 144', script)
        self.assertIn('"expected_axis_vectors": ' +
                      '[[0.0, 160000.0, 234100.0, 275500.0, 331000.0], '
                      '[273.15, 353.15, 423.15], [0.0, 18701.1, 37591.1, 56670.0]]', script)
        self.assertIn("id!==cfg.target_test_id", script)
        self.assertIn("Full Sport lookup differs from original source", script)
        self.assertEqual(len(AXES["GaugePressure"]), 5)


if __name__ == "__main__":
    unittest.main()
