import unittest
from tyres.reconstruction.runtime_contact_removal import contact_removal_decision,swap_remove_active


class RemovalTests(unittest.TestCase):
    def test_strict_two_sample_separation(self):
        args=dict(prior_state=1,other_state=0,active_index=2,offsets=((1,0,0),(99,0,0),(-1,0,0)),
                  normal=(0,1,0),angular_velocity=(0,0,1),linear_velocity=(0,2,0))
        result=contact_removal_decision(**args)
        self.assertEqual(result['separation_speeds'],(3,1));self.assertTrue(result['remove'])
        args['linear_velocity']=(0,1,0)
        self.assertFalse(contact_removal_decision(**args)['remove'])
        args['linear_velocity']=(0,2,0);args['other_state']=1
        self.assertFalse(contact_removal_decision(**args)['remove'])

    def test_swap_removed_slot_is_visited_next(self):
        result=swap_remove_active((5,9,20),1)
        self.assertEqual(result['active_pool_indices'],(5,20))
        self.assertEqual(result['active_index_writes'],{20:1,9:-1})
        self.assertEqual(result['loop_index_before_outer_increment'],0)
        self.assertEqual(swap_remove_active((5,),0)['active_index_writes'],{5:-1})


if __name__=='__main__':unittest.main()
