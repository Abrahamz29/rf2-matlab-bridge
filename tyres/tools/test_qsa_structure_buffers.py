"""Verify the Ultra-Fast observer against the scalar source reductions."""

from pathlib import Path
import math
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.qsa_observers import observe_ring
from tyres.tools.tyre_build_structure_buffers import _RingTemplate


class StructureRingTests(unittest.TestCase):
    def test_order_and_layout(self):
        inner = ((-.14, .22), (-.03, .31), (.06, .30), (.13, .22))
        outer = tuple((x * 1.03, r + .005) for x, r in inner)
        factors = (.5, .15, .95, .65)
        for sections, layers in ((5, 1), (12, 2), (17, 3)):
            with self.subTest(sections=sections, layers=layers):
                positions = []
                masses = []
                for sector in range(sections):
                    angle = sector * (2. * math.pi) / sections
                    for layer in range(layers):
                        for node, (x, radius) in enumerate(inner):
                            r = radius + .002 * layer + .00017 * sector
                            positions.append((x + .0008 * math.cos(angle), r * math.cos(angle) - .0003,
                                              r * math.sin(angle) + .0013 * node))
                            masses.append(.1 + .003 * node + .0045 * layer)
                template = _RingTemplate(masses, factors, inner, outer, sections, layers)
                for scale in (1., 1.01):
                    current = [tuple(value * scale for value in p) for p in positions]
                    expected = observe_ring(current, masses, factors, inner, outer,
                                            section_count=sections, layer_count=layers)
                    self.assertEqual(template.observe(current), expected)

    def test_zero_weight_and_nonfinite_positions(self):
        profile = [(0., 1.)]
        with self.assertRaises(ValueError):
            _RingTemplate([1.] * 4, [0.], profile, profile, 4, 1)
        template = _RingTemplate([1.] * 4, [1.], profile, profile, 4, 1)
        with self.assertRaises(ValueError):
            template.observe([(math.nan, 0., 0.)] * 4)


if __name__ == "__main__":
    unittest.main()
