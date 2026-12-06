"""Regression checks for the native-state comparison at a case handoff."""

import ctypes
from types import SimpleNamespace
import unittest

from tyres.reconstruction.qsa_patch_resident import Config, DP, UP, View
from tyres.tools.tyre_build_parallel_cases import _native_signature


def _native(history_counter=0):
    config = Config(N=2, L=2, S=4, cell_count=4)
    view = View(count=16, cell_count=4)
    config_lengths = {
        "m": 16, "g": 2, "indices": 32, "reference": 96, "scales": 4,
        "maps": 480, "ends": 8, "links": 64, "anchor_targets": 48, "anchor_k": 2, "plane_k": 2,
    }
    view_lengths = {"positions": 48, "velocities": 48, "forces": 48, "contact": 16, "records": 920}
    keep_alive = []
    for owner, lengths in ((config, config_lengths), (view, view_lengths)):
        for field, pointer in type(owner)._fields_:
            if field in lengths:
                scalar = ctypes.c_uint32 if pointer is UP else ctypes.c_double
                assert pointer in (UP, DP)
                array = (scalar * lengths[field])()
                setattr(owner, field, array)
                keep_alive.append(array)
    view.history[0] = history_counter
    feedback = SimpleNamespace(width_parameter=-1., patch_force=(0., 0.))
    return SimpleNamespace(config=config, view=view, feedback=feedback, keep_alive=keep_alive)


class ParallelCaseStateTest(unittest.TestCase):
    def test_native_buffers_compare_by_value_and_allow_counter_rebase(self):
        baseline = _native(0xfffffffc)
        candidate = _native(4)
        self.assertEqual(_native_signature(baseline), _native_signature(candidate))
        candidate.view.history[0] += 1
        self.assertNotEqual(_native_signature(baseline), _native_signature(candidate))

    def test_identical_positions_do_not_hide_different_controller_history(self):
        baseline = _native()
        candidate = _native()
        candidate.view.history[4] = 100
        self.assertNotEqual(_native_signature(baseline), _native_signature(candidate))

    def test_signed_zero_rotation_and_static_material_must_match(self):
        baseline = _native()
        for owner, field, different in (("view", "positions", -0.),
                                        ("view", "records", 1.),
                                        ("config", "scales", 1.)):
            with self.subTest(field=field):
                candidate = _native()
                getattr(getattr(candidate, owner), field)[0] = different
                self.assertNotEqual(_native_signature(baseline), _native_signature(candidate))


if __name__ == "__main__":
    unittest.main()
