"""Verify the live pre-display view, original unloaded header and checkpoint handoff."""

import ctypes as ct
from dataclasses import dataclass
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tyres.reconstruction.qsa_structural_pipeline import StructuralPipeline
from tyres.tools.tyre_build_structure_buffers import StructureBuffers
from tyres.tools.tyre_build_structure_observation import NativeAxisView, StructuralObservation


@dataclass
class _Metric:
    complete: bool = True


class ObservationTests(unittest.TestCase):
    def test_pre_display_and_checkpoint(self):
        inner = ((-.12, .22), (-.03, .31), (.07, .30), (.13, .22))
        outer = tuple((x * 1.03, r + .005) for x, r in inner)
        nodes = [SimpleNamespace(fields=[SimpleNamespace(key="RingAndRim", values=(weight,))])
                 for weight in (.7, .12, .83, .4)]
        for sections, layers in ((6, 2), (9, 3)):
            with self.subTest(sections=sections, layers=layers):
                points = [(x + .0007 * s, (r + .002 * layer) * math.cos(.003 + 2. * math.pi * s / sections),
                           (r + .002 * layer) * math.sin(2. * math.pi * s / sections))
                          for s in range(sections) for layer in range(layers) for x, r in inner]
                count = len(points)
                array = ct.c_double * (3 * count)
                state = SimpleNamespace(positions=array(*(v for row in points for v in row)),
                    velocities=array(), forces=array(), ramp=1., damping=.999, counter=999, plane_offset=-2.)
                template = SimpleNamespace(masses=tuple(.1 + .001 * i for i in range(count)),
                                           patch_force=(0., 0.), width_parameter=-1.)
                snapshot = SimpleNamespace(bulk_groups=("confirmed",))
                solver = SimpleNamespace(_failed=False, _state=state, _template=template, count=count,
                                         get_state=lambda: (snapshot, (0.,) * count))
                view = NativeAxisView(solver)
                obj = SimpleNamespace(model=SimpleNamespace(nodes=nodes), state=view,
                    prepared=SimpleNamespace(assembly_inputs=dict(sections=sections, layers=layers,
                        inner_geometry=inner, outer_geometry=outer), gas=SimpleNamespace(rim_volume=.01)),
                    atan2_fn=None, sin_cos_fn=None, last_completion=_Metric())
                obj.observe = lambda case: StructuralPipeline.observe(obj, case)
                observer = StructuralObservation(StructureBuffers())
                for case in range(3):
                    self.assertEqual(observer.observe(obj, case), obj.observe(case))
                before = observer.observe(obj, 0)
                state.positions[3 * layers * len(inner) + 1] += .02
                self.assertNotEqual(before, observer.observe(obj, 0))
                self.assertIs(view.materialize(), snapshot)
                self.assertEqual(view.bulk_groups, ("confirmed",))
                self.assertFalse(view.positions.flags.writeable)
                obj.atan2_fn = math.atan2
                self.assertEqual(observer.observe(obj, 0), obj.observe(0))


if __name__ == "__main__":
    unittest.main()
