import math
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_geometry import construct_inner_geometry,geometry_from_tgm
from tgm_input import load_tgm


class GeometryTests(unittest.TestCase):
    def test_straight_and_corner(self):
        result=construct_inner_geometry([(0,0,.1),(1,0,.1),(2,0,.1)])
        for node in result:
            self.assertAlmostEqual(node.inner[0],node.outer[0])
            self.assertAlmostEqual(node.inner[1],-.1)
            self.assertAlmostEqual(node.offset_distance,.1)
        corner=construct_inner_geometry([(0,0,.1),(1,0,.1),(1,1,.1)])[1]
        self.assertAlmostEqual(corner.inner[0],1.1)
        self.assertAlmostEqual(corner.inner[1],-.1)
        self.assertAlmostEqual(corner.offset_distance,math.sqrt(2)*.1)

    def test_override_and_translation(self):
        p=[(0,0,.1),(1,0,.1),(1,1,.1)]
        a=construct_inner_geometry(p,[None,(7,8),None])
        self.assertEqual(a[1].inner,(7,8));self.assertIsNone(a[1].offset_distance)
        b=construct_inner_geometry([(x+4,y-2,t) for x,y,t in p])
        c=construct_inner_geometry(p)
        for shifted,original in zip(b,c):
            self.assertAlmostEqual(shifted.inner[0],original.inner[0]+4)
            self.assertAlmostEqual(shifted.inner[1],original.inner[1]-2)

    def test_r1_strict_source(self):
        path=Path(__file__).resolve().parents[1]/'cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
        if not path.exists():self.skipTest('Local R1 unavailable')
        nodes=geometry_from_tgm(load_tgm(path))
        self.assertEqual(len(nodes),69)
        self.assertTrue(all(math.isfinite(v) for node in nodes for v in node.inner))
        for a,b in zip(nodes,reversed(nodes)):
            self.assertAlmostEqual(a.inner[0],-b.inner[0],places=12)
            self.assertAlmostEqual(a.inner[1],b.inner[1],places=12)


if __name__=='__main__':unittest.main()
