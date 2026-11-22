from pathlib import Path
import sys
import math
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_air_volume import air_volume


class AirVolumeTests(unittest.TestCase):
    def test_closed_triangular_prism(self):
        # Triangle circumradius2; axial length3; area=3sqrt(3),volume=9sqrt(3).
        positions=[(x,2*math.cos(s*2*math.pi/3),2*math.sin(s*2*math.pi/3)) for s in range(3) for x in (3,0)]
        result=air_volume(positions,(3,0),section_count=3,layer_count=1,rim_volume=.2)
        self.assertAlmostEqual(result.volume,9*math.sqrt(3)-.2)
        symmetric=air_volume(positions,(3,0),section_count=3,layer_count=1,rim_volume=.2,axisymmetric=True)
        self.assertAlmostEqual(result.volume,symmetric.volume)

    def test_only_inner_layer_and_rim_subtraction(self):
        positions=[]
        for s in range(4):
            for radius in (1,100):
                positions.extend((x,radius*math.cos(s*math.pi/2),radius*math.sin(s*math.pi/2)) for x in (2,0))
        result=air_volume(positions,(2,0),section_count=4,layer_count=2,rim_volume=.25)
        self.assertAlmostEqual(result.volume,3.75)


if __name__=='__main__':unittest.main()
