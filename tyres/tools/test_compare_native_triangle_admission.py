import unittest

from tyres.reconstruction.runtime_collision_prune import UNVISITED_DEPTH
from tyres.tools.compare_native_triangle_admission import bits,compare


PRIMITIVE=0x12345678


def row(index,active_index,fields):
    return dict(pool_index=index,active_index=active_index,fields_bits=tuple(fields))


def observation():
    old=[bits(UNVISITED_DEPTH),0,0,0,0,0]
    candidates=[dict(pool_index=2,depth=.1,point=(1.,2.,3.),normal=(0.,1.,0.)),
                dict(pool_index=5,depth=.4,point=(2.,3.,4.),normal=(1.,0.,0.))]
    pre=[row(2,0,old),row(5,-1,[bits(99.),0,0,0,0,0])]
    post=[row(2,0,[bits(.1),bits(0.),bits(1.),bits(0.),bits(2.),PRIMITIVE]),
          row(5,1,[bits(.4),bits(1.),bits(0.),bits(0.),bits(2.),PRIMITIVE])]
    return dict(result='nonempty_triangle',epochs=[{},dict(candidates=candidates)],
                admission=dict(pre=dict(phase='admission_pre',active_pool_indices=[2],candidate_records=pre),
                               post=dict(phase='admission_post',active_pool_indices=[2,5],candidate_records=post)))


class NativeAdmissionCompareTests(unittest.TestCase):
    def test_existing_and_new_contact_bit_exact(self):
        result=compare(observation(),PRIMITIVE)
        self.assertEqual((result['status'],result['exact_active_slots'],result['exact_qwords']),('exact',2,12))
        self.assertEqual((result['admitted_count'],result['selected_count'],result['sentinel_pre_count']),(1,2,1))

    def test_primitive_bit_divergence(self):
        data=observation()
        data['admission']['post']['candidate_records'][0]['fields_bits']=(
            *data['admission']['post']['candidate_records'][0]['fields_bits'][:5],PRIMITIVE+1)
        result=compare(data,PRIMITIVE)
        self.assertEqual(result['first_divergence']['field'],'primitive_pointer')

    def test_signed_zero_detected(self):
        data=observation();fields=list(data['admission']['post']['candidate_records'][0]['fields_bits'])
        fields[1]=bits(-0.0);data['admission']['post']['candidate_records'][0]['fields_bits']=fields
        self.assertEqual(compare(data,PRIMITIVE)['first_divergence']['field'],'normal_x')

    def test_active_list_order_detected(self):
        data=observation();data['admission']['post']['active_pool_indices']=[5,2]
        self.assertEqual(compare(data,PRIMITIVE)['first_divergence']['kind'],'active_list')


if __name__=='__main__':unittest.main()
