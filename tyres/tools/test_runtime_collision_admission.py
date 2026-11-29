import unittest
from tyres.reconstruction.runtime_collision_admission import CollisionCandidate,admit_prepared_candidates
from tyres.reconstruction.runtime_collision_prune import UNVISITED_DEPTH


class CandidateAdmissionTests(unittest.TestCase):
    def test_admission_duplicate_depth_and_strict_maximum(self):
        pool={3:dict(active_index=0,depth=.2),7:dict(active_index=-1,depth=99.)}
        def c(index,depth,primitive):return CollisionCandidate(index,depth,(2.,3.,4.),(5.,6.,7.),primitive)
        out=admit_prepared_candidates([3],pool,[c(7,.4,10),c(7,.4,11),c(3,.1,12),c(3,.5,13)])
        self.assertEqual(out['active_pool_indices'],(3,7))
        self.assertEqual([r['selected'] for r in out['trace']],[True,False,False,True])
        self.assertEqual(out['pool'][7]['primitive_pointer'],10)
        self.assertEqual(out['pool'][3]['primitive_pointer'],13)
        self.assertEqual(out['pool'][7]['plane_constant'],(3.*6.+2.*5.)+4.*7.)
        self.assertEqual(pool[7]['active_index'],-1)

    def test_admission_below_sentinel_keeps_sentinel(self):
        c=CollisionCandidate(1,UNVISITED_DEPTH-1.,(0.,)*3,(0.,1.,0.),5)
        out=admit_prepared_candidates([],{1:dict(active_index=-1,depth=0.)},[c])
        self.assertEqual(out['active_pool_indices'],(1,))
        self.assertFalse(out['trace'][0]['selected'])
        self.assertEqual(out['pool'][1]['depth'],UNVISITED_DEPTH)

    def test_capacity_and_unmapped_rejected(self):
        c=CollisionCandidate(1,.1,(0.,)*3,(0.,1.,0.),5)
        with self.assertRaises(ValueError):admit_prepared_candidates([],{1:dict(active_index=-1,depth=0.)},[c],capacity=1)
        with self.assertRaises(ValueError):admit_prepared_candidates([],{},{c})
        with self.assertRaisesRegex(ValueError,'pointer list'):
            admit_prepared_candidates([],{1:dict(active_index=0,depth=0.)},[c],capacity=2)


if __name__=='__main__':unittest.main()
