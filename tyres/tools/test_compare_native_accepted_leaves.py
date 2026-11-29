import copy
import math
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from compare_native_accepted_leaves import compare_records


class AcceptedReplayTests(unittest.TestCase):
    vertices=((0.,0.,0.),(1.,0.,0.),(0.,0.,1.))
    leaf=dict(segment_index=3,pool_index=12,start=(.25,1.,.25),end=(.25,-.5,.25))
    native=dict(pool_index=12,depth=.5,point=(.25,0.,.25),normal=(0.,1.,0.))

    def test_exact_analytic_record(self):
        r=compare_records(self.vertices,[self.leaf],[self.native])
        self.assertEqual((r['status'],r['exact_fields'],r['compared_fields']),('exact',8,8))

    def test_one_ulp_first_divergence(self):
        native=copy.deepcopy(self.native);native['depth']=math.nextafter(.5,1.)
        r=compare_records(self.vertices,[self.leaf],[native])
        self.assertEqual(r['exact_fields'],7)
        self.assertEqual(r['first_divergence']['differences'][0]['field'],'depth')

    def test_signed_zero_is_not_bit_exact(self):
        native=copy.deepcopy(self.native);native['normal']=(-0.,1.,0.)
        self.assertEqual(compare_records(self.vertices,[self.leaf],[native])['status'],'divergence')

    def test_rejected_native_candidate_diagnosed(self):
        leaf=copy.deepcopy(self.leaf);leaf['start']=(2.,1.,2.);leaf['end']=(2.,-.5,2.)
        r=compare_records(self.vertices,[leaf],[self.native])
        self.assertIn('rejected',r['first_divergence']['error'])

    def test_shape_empty_and_id(self):
        with self.assertRaises(ValueError):compare_records(self.vertices,[self.leaf],[])
        self.assertEqual(compare_records([],[],[])['status'],'empty_observation')
        native=copy.deepcopy(self.native);native['pool_index']=13
        self.assertEqual(compare_records(self.vertices,[self.leaf],[native])['first_divergence']['differences'][0]['field'],'pool_index')


if __name__=='__main__':unittest.main()
