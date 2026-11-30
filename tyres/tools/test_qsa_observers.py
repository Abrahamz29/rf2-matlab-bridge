from pathlib import Path
import sys
import unittest
import math

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_observers import ring_center,ring_inertia,total_inertia,total_center,ring_rotation,observe_ring


class ObserverTests(unittest.TestCase):
    def test_profile_weights_repeat_across_layers_and_sections(self):
        positions=[(0,0,0),(2,0,0)]*4
        masses=[1,2]*4
        result=ring_center(positions,masses,[1,.5],section_count=2,layer_count=2)
        self.assertEqual(result.center,(1,0,0))
        self.assertEqual(result.total_weight,8)
        self.assertEqual(result.weights,(1,)*8)
        self.assertEqual(ring_inertia(positions,masses,[1,.5],section_count=2,layer_count=2),(0,8,8))
        self.assertEqual(total_inertia(positions,masses,native_total_center=(0,0,0)),(0,32,32))

    def test_translation_invariance(self):
        positions=[(0,1,0),(0,-1,0),(0,0,1),(0,0,-1)]
        shifted=[tuple(v+d for v,d in zip(p,(3,4,5))) for p in positions]
        self.assertEqual(ring_inertia(shifted,[2]*4,[1],section_count=4,layer_count=1),(8,4,4))
        self.assertEqual(ring_center(shifted,[2]*4,[1],section_count=4,layer_count=1).center,(3,4,5))

    def test_rejected_dimensions_and_zero_weight(self):
        with self.assertRaises(ValueError):ring_center([(0,0,0)],[1],[0],section_count=1,layer_count=1)
        with self.assertRaises(ValueError):ring_center([(0,0,0)],[1],[1],section_count=2,layer_count=1)

    def test_total_center_and_own_center_inertia(self):
        self.assertEqual(total_center([(0,0,0),(3,0,0)],[2,1]).center,(1,0,0))
        self.assertEqual(total_inertia([(0,0,0),(3,0,0)],[2,1]),(0,6,6))

    def test_axial_rotation_and_observation_interface(self):
        profile=[(-.2,1),(.2,1)]
        positions=[];angle=.12
        for section in range(8):
            theta=section*2*math.pi/8
            for x,r in profile:
                positions.append((x+2,r*math.cos(theta+angle)+3,r*math.sin(theta+angle)+4))
        result=ring_rotation(positions,[1]*16,[1,1],profile,profile,section_count=8,layer_count=1)
        self.assertAlmostEqual(result.rotation[0],angle,places=14)
        observation=observe_ring(positions,[1]*16,[1,1],profile,profile,section_count=8,layer_count=1)
        self.assertEqual(observation.rotation,result.rotation)
        for value,expected in zip(observation.center,(2,3,4)):self.assertAlmostEqual(value,expected)
        self.assertEqual(len(result.wrapped_angle_differences),16)
        callbacks=dict(atan2_fn=math.atan2,
                       sin_cos_fn=lambda theta:(math.sin(theta),math.cos(theta)))
        explicit=ring_rotation(positions,[1]*16,[1,1],profile,profile,
                               section_count=8,layer_count=1,**callbacks)
        self.assertEqual(explicit,result)
        self.assertEqual(observe_ring(positions,[1]*16,[1,1],profile,profile,
                                      section_count=8,layer_count=1,**callbacks),observation)


if __name__=='__main__':unittest.main()
