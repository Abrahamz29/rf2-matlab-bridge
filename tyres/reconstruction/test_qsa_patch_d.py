import unittest

from tyres.reconstruction.qsa_patch_d import patch_d_case, patch_d_material, patch_d_node


class PatchDTests(unittest.TestCase):
    def test_constant_negative_curve(self):
        samples = [(i * 0.01, -0.004) for i in range(10)]
        trace = patch_d_node(samples, 0.005)
        self.assertEqual(len(trace.dense_x), 37)
        self.assertEqual(len(trace.final_depths), 12)
        for value in trace.final_depths:
            self.assertAlmostEqual(value, -0.004, places=12)

    def test_positive_values_clamp_to_zero(self):
        samples = [(i * 0.01, 0.002) for i in range(10)]
        trace = patch_d_node(samples, 0.005)
        self.assertEqual(trace.final_depths, (0.0,) * 12)

    def test_dense_kink_correction_changes_three_pre_anchor_points(self):
        samples = [(i * 0.01, 0.001 + (0.01 if i == 2 else 0.0)) for i in range(10)]
        trace = patch_d_node(samples, 0.005)
        self.assertAlmostEqual(trace.dense_y[4], samples[1][1])
        self.assertAlmostEqual(trace.dense_y[8], samples[2][1])
        self.assertNotAlmostEqual(trace.dense_y[5], 0.0035)

    def test_case_is_depth_major_and_float32(self):
        records = [
            [(i * 0.01, -(node + 1) * 0.0001) for node in range(13)]
            for i in range(10)
        ]
        payload = patch_d_material(records, 0.005)
        self.assertEqual(len(payload), 156)
        for depth in range(12):
            self.assertAlmostEqual(payload[depth * 13], -0.0001)
            self.assertAlmostEqual(payload[depth * 13 + 12], -0.0013)
        all_materials = patch_d_case([records, records], 0.005)
        self.assertEqual(all_materials, payload + payload)

    def test_rejects_nonmonotone_sample_axis(self):
        samples = [(i * 0.01, -0.001) for i in range(10)]
        samples[4] = samples[3]
        with self.assertRaises(ValueError):
            patch_d_node(samples, 0.005)


if __name__ == '__main__':
    unittest.main()
