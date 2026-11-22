import unittest
from types import SimpleNamespace as S
from tyres.reconstruction.runtime_contact_torque_tail import normal_torque_increment,apply_contact_torque_tail

class TorqueTailTests(unittest.TestCase):
    def test_normal_torque_and_axial_subtraction(self):
        self.assertEqual(normal_torque_increment(3.,(0.,1.,0.),(1.,0.,2.),(0.,0.,0.)),(-6.,0.,3.))
        dispatch=S(branch='stick',state=S(anchor=(1.,0.,2.)))
        phase=dict(dispatch=dispatch,stages={'initial_history':S(auxiliary_normal=3.)})
        replay=dict(torque_before_tail=(-5.,2.,4.),contacts=[dict(pool_index=7,result=dict(geometry=S(normal=(0.,1.,0.)),bristles=[dict(bristle=0,replay=phase)]))])
        out=apply_contact_torque_tail(replay,axis_a=(1.,0.,0.),ring_center=(0.,0.,0.))
        self.assertEqual(out['torque_after_tail'],(1.,2.,4.))
        dispatch.branch='nonpositive_load_state_clear'
        self.assertEqual(apply_contact_torque_tail(replay,axis_a=(1.,0.,0.),ring_center=(0.,0.,0.))['torque_after_tail'],(-5.,2.,4.))

if __name__=='__main__':unittest.main()
