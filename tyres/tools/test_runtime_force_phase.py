"""Boundary evidence admission: never validate a silently truncated comparison."""
from copy import deepcopy
import unittest
from tyres.reconstruction.runtime_force_phase import validate_phase_pair


def pair():
    contact=dict(pool_index=4,active_index=0,anchors=((0.,)*3,)*2,
                 history_velocity=((0.,)*2,)*2,
                 thermal_state=dict(temperatures=(300.,)*5,coefficients_40_58=(1.,)*4))
    enter=dict(phase='989870_enter',invocation=1,runtime='0x12340',
               force=(0.,)*3,torque=(0.,)*3,runtime_contacts=dict(contacts=[contact]))
    leave=deepcopy(enter);leave.update(phase='989870_leave',active_pool_indices=[4])
    return enter,leave


class PhaseEvidenceTests(unittest.TestCase):
    def test_retained_and_removed_records(self):
        enter,leave=pair();validate_phase_pair(enter,leave)
        leave['active_pool_indices']=[]
        leave['runtime_contacts']['contacts'][0]['active_index']=-1
        validate_phase_pair(enter,leave)

    def test_missing_removed_record_rejected(self):
        enter,leave=pair();leave['runtime_contacts']['contacts']=[]
        leave['active_pool_indices']=[]
        with self.assertRaisesRegex(ValueError,'every entry'):validate_phase_pair(enter,leave)

    def test_truncated_vectors_rejected(self):
        for field in ('force','torque'):
            enter,leave=pair();leave[field]=(0.,0.)
            with self.assertRaises(ValueError):validate_phase_pair(enter,leave)
        for field in ('anchors','history_velocity'):
            enter,leave=pair();leave['runtime_contacts']['contacts'][0][field]=()
            with self.assertRaises(ValueError):validate_phase_pair(enter,leave)
        for field in ('temperatures','coefficients_40_58'):
            enter,leave=pair();leave['runtime_contacts']['contacts'][0]['thermal_state'][field]=()
            with self.assertRaises(ValueError):validate_phase_pair(enter,leave)

    def test_wrong_epoch_duplicate_and_wrong_active_order_rejected(self):
        for change in ('epoch','duplicate','index'):
            enter,leave=pair()
            if change=='epoch':leave['invocation']=2
            elif change=='duplicate':leave['runtime_contacts']['contacts']*=2
            else:leave['runtime_contacts']['contacts'][0]['active_index']=1
            with self.assertRaises(ValueError):validate_phase_pair(enter,leave)


if __name__=='__main__':unittest.main()
