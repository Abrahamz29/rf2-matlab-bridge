import math
import unittest
from tyres.reconstruction.qsa_display import update_axisymmetric_display
from tyres.reconstruction.qsa_step import StepState


class DisplayTests(unittest.TestCase):
    def fixture(self):
        return StepState(((1., 2., 3.),) + ((9., 9., 9.),) * 3,
                         ((4., 5., 6.),) + ((8., 8., 8.),) * 3,
                         ((7., 7., 7.),) * 4, (1.,) * 4, (),
                         1., 42, .99, -2., (0., 0.), -1.)

    def call(self, state, counter, symmetric=True):
        return update_axisymmetric_display(state, symmetric=symmetric, counter=counter,
                                           profile_count=1, layer_count=1, section_count=4)

    def test_controller_cadence_and_inactive_mode(self):
        state = self.fixture()
        for counter in range(7):
            result = self.call(state, counter)
            self.assertIs(result.state, state)
            self.assertFalse(result.expanded)
            self.assertEqual(result.counter, counter + 1)
        result = self.call(state, 7, False)
        self.assertIs(result.state, state)
        self.assertEqual(result.counter, 7)

    def test_expansion_preserves_all_solver_history(self):
        state = self.fixture()
        result = self.call(state, 7)
        self.assertTrue(result.expanded)
        self.assertEqual(result.state.positions[0], state.positions[0])
        self.assertEqual(result.state.velocities[0], state.velocities[0])
        for actual, expected in zip(result.state.positions[1], (1., -3., 2.)):
            self.assertAlmostEqual(actual, expected)
        for actual, expected in zip(result.state.velocities[2], (4., -5., -6.)):
            self.assertAlmostEqual(actual, expected)
        for name in ('forces', 'masses', 'bulk_groups', 'ramp', 'step_counter',
                     'damping', 'plane_offset', 'patch_force', 'width_parameter'):
            self.assertEqual(getattr(result.state, name), getattr(state, name))
        self.assertEqual(state.positions[1], (9., 9., 9.))
        self.assertEqual(self.call(state, 0xffffffff).counter, 0)

    def test_invalid_counter(self):
        with self.assertRaises(ValueError):
            self.call(self.fixture(), -1)


if __name__ == '__main__':
    unittest.main()
