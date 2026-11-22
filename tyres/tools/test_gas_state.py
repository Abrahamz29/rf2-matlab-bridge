import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'reconstruction'))
from gas_state import initialize_gas


class GasStateTests(unittest.TestCase):
    def test_gauge_conversion_and_equation(self):
        state = initialize_gas(.02, 210000., 348.15)
        self.assertEqual(state.absolute_pressure_pa, 311325.)
        self.assertAlmostEqual(state.amount_mol * 8.31447215 * state.temperature_k,
                               state.absolute_pressure_pa * state.volume_m3)

    def test_scaling_and_zero_gauge(self):
        base = initialize_gas(.02, 0., 300.)
        self.assertEqual(base.absolute_pressure_pa, 101325.)
        self.assertEqual(initialize_gas(.04, 0., 300.).amount_mol, 2 * base.amount_mol)
        self.assertEqual(initialize_gas(.02, 0., 600.).amount_mol, base.amount_mol / 2)

    def test_invalid_inputs(self):
        for inputs in [(0, 0, 300), (.02, -101325, 300), (.02, 0, 0),
                       (.02, float('nan'), 300), (.02, 0, float('inf'))]:
            with self.subTest(inputs=inputs), self.assertRaises(ValueError):
                initialize_gas(*inputs)


if __name__ == '__main__':
    unittest.main()
