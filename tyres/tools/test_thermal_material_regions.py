from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_material import MaterialTable
from runtime_table import select_seven_nodes
from thermal_material_regions import MaterialNode,integrate_material_regions


class ThermalRegionsTests(unittest.TestCase):
    def test_constant_material_distinct_geometry(self):
        table=MaterialTable([(298.15,1000,2,3,4,500,6)])
        nodes=[MaterialNode(.02,.003,table,table,(2,3,4))]*10
        geometry=[(i,0) for i in range(10)]
        regions=integrate_material_regions(geometry,[(2*i,0) for i in range(10)],nodes,crossings=(1,8))
        self.assertEqual([r.index for r in regions],list(range(-1,8)))
        for r in regions:
            self.assertAlmostEqual(r.width0,1)
            self.assertAlmostEqual(r.width_e8,2)
            self.assertEqual(r.values,(.017,1000,2,3,4,500,6,12,18,24,.003,1000,2,3,4,500,6))
            self.assertEqual(r.contributions[-1].running_integrals,r.integrals)
        self.assertEqual(tuple(r.center for r in regions[1:8]),select_seven_nodes(geometry,1,8))

    def test_linear_property_exact_integral_at_reference_temperature(self):
        geometry=[(0,0),(.5,0),(2,0),(4,0),(9,0)]
        nodes=[]
        for x,_ in geometry:
            # Both temperatures straddle298.15; reference density=10+2*x.
            table=MaterialTable([(288.15,2*x,1,1,1,1,2),(308.15,20+2*x,1,1,1,1,2)])
            nodes.append(MaterialNode(.02,.003,table,table,(1,1,1)))
        regions=integrate_material_regions(geometry,geometry,nodes,crossings=(1,3))
        start=0.
        for region in regions:
            self.assertAlmostEqual(region.values[1],10+2*(start+region.width0/2))
            self.assertAlmostEqual(sum(c.length for c in region.contributions),region.width0)
            start+=region.width0
        self.assertAlmostEqual(sum(r.integrals[1] for r in regions),171)

    def test_invalid_geometry(self):
        table=MaterialTable([(298.15,1,1,1,1,1,1)])
        nodes=[MaterialNode(.02,.003,table,table,(1,1,1))]*3
        with self.assertRaises(ValueError):
            integrate_material_regions([(0,0)]*3,[(0,0)]*3,nodes,crossings=(.2,1.8))


if __name__=='__main__':unittest.main()
