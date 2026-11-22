import math
from pathlib import Path
import unittest
from tyres.reconstruction.native_sse import load_rsqrtss
from tyres.reconstruction.runtime_bristle_sliding import sliding_continuation

HELPER=Path(__file__).resolve().parents[1]/'output/reconstruction/native/rf2_sse.dll'


@unittest.skipUnless(HELPER.exists(),'Build the local SSE helper to run hardware checks')
class NativeSseTests(unittest.TestCase):
    def test_inverted_tetra_repair_uses_hardware_and_preserves_actual_positions(self):
        from tyres.reconstruction.qsa_bulk import initialize_tetra,inverted_tetra_deformation,update_rotation
        reference=((0.,0.,0.),(1.,0.,0.),(0.,1.,0.),(0.,0.,1.))
        inverted=((0.,0.,0.),(1.,0.,0.),(0.,1.,0.),(0.,0.,-.25))
        mapping=initialize_tetra(reference,1000.,.3).geometry_map
        primitive=load_rsqrtss(HELPER)
        with self.assertRaises(NotImplementedError):update_rotation(inverted,mapping)
        repair=inverted_tetra_deformation(inverted,mapping,rsqrtss=primitive)
        self.assertEqual(repair['selected_vertex'],0)
        self.assertEqual(repair['repaired_positions'][1:],inverted[1:])
        self.assertEqual(inverted[0],(0.,0.,0.))
        a=repair['matrix']
        determinant=(a[3]*a[2]-a[0]*a[5])*a[7]+(a[5]*a[1]-a[4]*a[2])*a[6]+(a[0]*a[4]-a[3]*a[1])*a[8]
        self.assertGreater(determinant,0.)
        rotation=update_rotation(inverted,mapping,rsqrtss=primitive)
        for i in range(3):
            for j in range(3):
                self.assertAlmostEqual(sum(rotation[3*i+k]*rotation[3*j+k] for k in range(3)),float(i==j),places=6)

    def test_hardware_special_values_and_finite_approximation(self):
        primitive=load_rsqrtss(HELPER)
        self.assertEqual(primitive(0.),math.inf)
        self.assertEqual(primitive(math.inf),0.)
        self.assertTrue(math.isnan(primitive(-1.)))
        for value in (1.,2.,4.,25.,100.):
            self.assertLess(abs(primitive(value)*math.sqrt(value)-1.),.0004)

    def test_real_hardware_bristle_continuation(self):
        result=sliding_continuation(entry_state=2,contact_point=(0.,0.,0.),ring_center=(0.,1.,0.),
            tangent0=(1.,0.,0.),normal=(0.,1.,0.),tangent1=(0.,0.,1.),
            tangent_velocity=(3.,4.),history_velocity=(3.,4.),inverse_spring=(.001,.001),
            spring=(1000.,1000.),damping=(0.,0.),effective_load=100.,normal_load=100.,
            kinetic_coefficient=.8,static_coefficient=1.,rsqrtss=load_rsqrtss(HELPER))
        self.assertEqual(result.next_state,2)
        self.assertGreater(result.sliding_power_unscaled,0.)
        self.assertAlmostEqual(result.tangent_force[1]/result.tangent_force[0],4./3.)
        self.assertLess(abs(math.hypot(*result.tangent_force)-80.),.04)
        self.assertEqual(result.history_velocity,(3.,4.))


if __name__=='__main__':unittest.main()
