import unittest
from types import SimpleNamespace
from tyres.reconstruction.runtime_active_contacts import replay_active_contacts


def result(value,remove=False):
    rows=[dict(bristle=j,replay=dict(status='complete',dispatch=SimpleNamespace(world_force=(v,0.,0.),world_torque=(0.,v,0.)))) for j,v in enumerate(value)]
    return dict(status='two_bristles_complete',bristles=rows,removed=remove)


class ActiveContactsTests(unittest.TestCase):
    def test_swap_visits_last_next_and_preserves_sequential_sum(self):
        calls=[]
        def replay(pool,index):
            calls.append((pool,index))
            return result({10:(1e16,1.),30:(-1e16,2.),20:(3.,4.)}[pool],pool==10)
        out=replay_active_contacts([10,20,30],replay,initial_force=(0.,0.,0.),initial_torque=(0.,0.,0.))
        self.assertEqual(calls,[(10,0),(30,0),(20,1)])
        self.assertEqual(out['active_pool_indices'],(30,20))
        self.assertEqual(out['active_indices'],{10:-1,30:0,20:1})
        self.assertEqual(out['force_before_tail'],(9.,0.,0.))
        self.assertEqual(out['torque_before_tail'],(0.,9.,0.))

    def test_remove_last_and_noop_preserve_explicit_seed(self):
        def replay(pool,index):
            r=result((0.,0.),True)
            for row in r['bristles']:row['replay']=dict(status='whole_contact_gate_noop',dispatch=None)
            return r
        out=replay_active_contacts([1],replay,initial_force=(1.,2.,3.),initial_torque=(4.,5.,6.))
        self.assertEqual(out['active_pool_indices'],())
        self.assertEqual(out['active_indices'],{1:-1})
        self.assertEqual(out['force_before_tail'],(1.,2.,3.))

    def test_missing_contact_cannot_be_a_complete_sum(self):
        with self.assertRaisesRegex(ValueError,'Incomplete contact'):
            replay_active_contacts([1],lambda p,i:{'status':'unsupported'},initial_force=(0.,)*3,initial_torque=(0.,)*3)


if __name__=='__main__':unittest.main()
