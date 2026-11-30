import unittest
import struct

from tyres.reconstruction.qsa_patch_d import patch_d_case, patch_d_material, patch_d_node


class PatchDTests(unittest.TestCase):
    def test_constant_negative_curve(self):
        samples = [(i * 0.01, -0.004) for i in range(10)]
        trace = patch_d_node(samples, 0.005)
        self.assertEqual(len(trace.dense_x), 37)
        self.assertEqual(len(trace.final_depths), 12)
        for value in trace.final_depths:
            self.assertAlmostEqual(value, -0.004, places=12)

    def test_only_first_depth_is_clamped_to_zero(self):
        samples = [(i * 0.01, 0.002) for i in range(10)]
        trace = patch_d_node(samples, 0.005)
        self.assertEqual(trace.final_depths[0], 0.0)
        self.assertGreater(trace.final_depths[1], 0.0)
        self.assertAlmostEqual(trace.final_depths[-1], 0.002, places=10)

    def test_native_sport_first_patch_node(self):
        # One same-epoch node trace from the bounded Sport225 case-0 capture.
        x = (-0.02128845765046511, -0.016406460512246257,
             -0.011524463374027405, -0.006642466235808608,
             -0.0017604690975897563, 0.0031215280406290957,
             0.008003525178847892, 0.012885522317066744,
             0.01776751945528554, 0.022649516593504393)
        y = (-1361732.5921688532, -1172493.0954571012,
             -983253.5987453493, -794014.1020335995,
             -604774.6053218476, -415535.1086100957,
             -226295.61189834596, -37056.11518659408,
             152183.38152515565, 341422.87823690753)
        native = (-536534.0625, -413958.4375, -291382.875,
                  -168807.28125, -46231.69921875, 76343.8828125,
                  198919.46875, 321495.0625, 444070.625,
                  566646.1875, 689221.8125, 811797.375)
        trace = patch_d_node(tuple(zip(x, y)), 0.0031622026918008347)
        self.assertEqual(tuple(struct.pack('<f', value) for value in trace.final_depths),
                         tuple(struct.pack('<f', value) for value in native))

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
