import unittest
from dataclasses import replace
from tyres.reconstruction.qsa_bulk_topology import AxisymmetricBulkTopology
from tyres.tools import test_qsa_axisymmetric_driver as fixtures


class TopologyTests(unittest.TestCase):
    def test_every_cell_identity_and_dimensions_checked(self):
        state, _, _ = fixtures.DriverTests().fixture()
        index = AxisymmetricBulkTopology.prepare(state.bulk_groups, len(state.positions))
        index.validate(state.bulk_groups, len(state.positions))
        with self.assertRaises(ValueError): index.validate(state.bulk_groups, len(state.positions)+1)
        groups = [list(g) for g in state.bulk_groups]
        color = next(i for i, g in enumerate(groups) if g)
        cell = groups[color][-1]
        groups[color][-1] = replace(cell, nodes=tuple(list(cell.nodes)))
        with self.assertRaisesRegex(ValueError, 'endpoints changed'):
            index.validate(groups, len(state.positions))
        with self.assertRaises(TypeError): index.index()[0] = (1, 2)

    def test_complete_block_exact_with_only_topology_cache_changed(self):
        from tyres.reconstruction.qsa_automated import run_structural_block, AdaptiveHistory
        from tyres.reconstruction.qsa_step import GasSettings
        state, inputs, contact = fixtures.DriverTests().fixture()
        kw = dict(assembly_inputs=inputs, gas=GasSettings(True,0.,0.,0.,0.),
                  axisymmetric=True, plane_magnitudes=contact,
                  adaptive_history=AdaptiveHistory(0,0.,0.,0.,0), round_to_int=round,
                  step_factor=.13, time_scale=1e-6)
        self.assertEqual(run_structural_block(state,reuse_bulk_topology=False,**kw),
                         run_structural_block(state,reuse_bulk_topology=True,**kw))


if __name__ == '__main__': unittest.main()
