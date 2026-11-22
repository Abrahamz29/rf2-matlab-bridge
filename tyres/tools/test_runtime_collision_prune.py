import math
import struct
import unittest
from tyres.reconstruction.runtime_collision_prune import prune_collision_contacts,UNVISITED_DEPTH


class CollisionPruneTests(unittest.TestCase):
    def test_swap_revisits_replacement_and_resets_only_survivors(self):
        depths={1:0.,2:.2,3:-.1,4:.4}
        out=prune_collision_contacts([1,2,3,4],depths)
        self.assertEqual(out['visited_pool_indices'],(1,4,2,3))
        self.assertEqual(out['active_pool_indices'],(4,2))
        self.assertEqual(out['active_indices'],{1:-1,2:1,3:-1,4:0})
        self.assertEqual(out['depth_writes'],{4:UNVISITED_DEPTH,2:UNVISITED_DEPTH})
        self.assertEqual(depths,{1:0.,2:.2,3:-.1,4:.4})

    def test_all_removed_including_signed_zero(self):
        out=prune_collision_contacts([1,2,3],{1:-0.,2:-1.,3:0.})
        self.assertEqual(out['active_pool_indices'],())
        self.assertEqual(out['active_indices'],{1:-1,2:-1,3:-1})
        self.assertEqual(out['depth_writes'],{})

    def test_exact_sentinel_and_empty_input(self):
        self.assertEqual(struct.unpack('<Q',struct.pack('<d',UNVISITED_DEPTH))[0],0xc7efffffe0000000)
        self.assertEqual(prune_collision_contacts([],{} )['trace'],[])

    def test_missing_nonfinite_duplicate_rejected(self):
        for active,depths in (([1],{}),([1],{1:math.nan}),([1],{1:math.inf}),([1,1],{1:1.})):
            with self.assertRaises(ValueError):prune_collision_contacts(active,depths)


if __name__=='__main__':unittest.main()
