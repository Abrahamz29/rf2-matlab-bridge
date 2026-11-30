from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_ply import prepared_profile_slots,accumulate_ply,geometric_ply_weight


class PlyTests(unittest.TestCase):
    def test_end_direction_preserves_volume_before_rejection(self):
        for profile,direction in ((0,5),(0,6),(0,7),(1,1),(1,2),(1,3)):
            profiles=prepared_profile_slots([[2]*8]*2)
            result=accumulate_ply(profiles,profile,direction,3,.1,(1000,20,0,1,0,0),(500,40,0,.5,0,0))
            slot=profiles[profile].slots[direction]
            self.assertFalse(result.accepted_neighbor)
            self.assertAlmostEqual(slot.reference_volume_sum,.3)
            self.assertAlmostEqual(slot.current_volume_sum,.6)
            self.assertEqual(slot.tension,0)
            self.assertEqual(sum(p.mass for p in profiles),0)

    def test_all_eight_directions_split(self):
        for direction in range(8):
            profiles=prepared_profile_slots([[2]*8]*3)
            result=accumulate_ply(profiles,1,direction,3,.1,(1000,20,0,1,0,0),(500,40,0,.5,0,0))
            slot=profiles[1].slots[direction]
            self.assertAlmostEqual(slot.tension,3)
            self.assertAlmostEqual(slot.compression,1.5)
            self.assertFalse(slot.bypass_transition)
            self.assertAlmostEqual(sum(p.mass for p in profiles),300)
            self.assertAlmostEqual(profiles[1].mass,300 if direction in (0,4) else 150)
            self.assertEqual(len(result.mass_recipients),1 if direction in (0,4) else 2)

    def test_native_multiplication_order(self):
        profiles=prepared_profile_slots([[1e-200]*8])
        # Native thickness*.5 first remains finite; multiplying thickness by
        # geometric weight first would overflow despite finite final result.
        result=accumulate_ply(profiles,0,0,2,1e308,(1,0,0,1,0,0),(1,0,0,1,0,0))
        self.assertEqual(result.reference_volume,1e108)
        self.assertEqual(profiles[0].slots[0].tension,0)

    def test_current_volume_divide_vs_reciprocal_last_bit(self):
        rest=0.014930321509747421
        weight=0.004449179972908947
        ref=(1200.,0.,0.,1.,0.,0.)
        current=(1190.,0.,0.,1.,0.,0.)
        results=[]
        for divide in (True,False):
            profiles=prepared_profile_slots([[rest]*8])
            result=accumulate_ply(profiles,0,3,weight,0.000421,ref,current,
                                  divide_current_volume=divide)
            results.append(result.current_volume)
        self.assertEqual([x.hex() for x in results],
                         ['0x1.e47d98c992437p-27','0x1.e47d98c992438p-27'])

    def test_geometric_projection(self):
        self.assertEqual(geometric_ply_weight((0,0,0),(0,2,0),(0,3,0),(0,4,0),(0,5,0)),0)
        self.assertEqual(geometric_ply_weight((1,0,0),(1,2,0),(1,0,4),(99,6,0),(-99,0,8)),5)


if __name__=='__main__':unittest.main()
