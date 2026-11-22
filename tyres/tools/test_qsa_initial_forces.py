import math
import unittest
from tyres.reconstruction.qsa_initial_forces import (
    Selection, selection_descriptor, distribution_reciprocals, initial_forces)


class InitialForceTests(unittest.TestCase):
    def test_descriptor_and_fraction(self):
        d=selection_descriptor([-.3,-.2,.1],3.0)
        self.assertEqual(d,Selection(-.285,1,1.0))
        self.assertEqual(selection_descriptor([-.3],2.5).edge_fraction,.75)

    def test_mass_distribution_and_outer_layer_selection(self):
        p=[(1,-2,0),(1,-2,0)]*4; m=[10,2]*4
        d=Selection(-1,1,.5)
        r=distribution_reciprocals(p,m,[-2],layers=2,sections=4,selection=d)
        self.assertEqual(r,(1/16,1/4,1/20,1/4,1/32,1/8,1/40,1/8))
        f=initial_forces(p,m,[-2],layers=2,sections=4,selection=d,reciprocals=r,
                         patch_force=(8,4),selected_force=(16,8,4))
        self.assertEqual(f[0],(0,0,0))
        self.assertEqual(f[1],(8,2,3))
        self.assertEqual(f[3],(6,2,2))
        self.assertEqual(f[5],(4,2,1))
        self.assertEqual(tuple(sum(row[c] for row in f) for c in range(3)),(24,8,8))

    def test_torque_distribution(self):
        p=[(0,-2,0),(0,0,-2),(0,2,0),(0,0,2)]; m=[1]*4
        d=Selection(-1,2,1)
        r=distribution_reciprocals(p,m,[-2],layers=1,sections=4,selection=d)
        f=initial_forces(p,m,[-2],layers=1,sections=4,selection=d,reciprocals=r,
                         selected_torque=(8,0,0))
        self.assertEqual(f,((0,0,-1),(0,1,0),(0,0,1),(0,-1,0)))
        self.assertEqual(sum(y*fz-z*fy for (_,y,z),(_,fy,fz) in zip(p,f)),8)

    def test_rotation_blend_and_neighbour_wrap(self):
        p=[(0,-2,0),(0,0,-2),(0,2,0),(0,0,2)]; m=[1]*4
        kwargs=dict(layers=1,sections=4,selection=Selection(-3,0,1),reciprocals=(1,)*8,angular_speed=3)
        f=initial_forces(p,m,[-2],**kwargs)
        self.assertEqual(f[0],(0,-18,0))
        g=initial_forces(p,m,[-2],rotational_blend=1,**kwargs)
        discrete=-((3*4)*0.15915494309189535)**2
        expected=(((2/6+0)+((0+2/6)-(-2)))*discrete-(-18))*1+(-18)
        self.assertEqual(g[0][1],expected)

    def test_empty_selection_native_infinite_normalizers(self):
        r=distribution_reciprocals([(1,1,1)],[1],[1],layers=1,sections=1,selection=Selection(0,0,1))
        self.assertEqual(r,(math.inf,)*8)
        with self.assertRaises(ValueError):
            initial_forces([],[],[],layers=1,sections=1,selection=Selection(0,0,1),reciprocals=(1,)*8)

    def test_reference_angle_uses_global_state_index_in_force_only(self):
        p=[(10,10,10)]*8; m=[1]*8; d=Selection(-1,2,1)
        r=distribution_reciprocals(p,m,[-2],layers=2,sections=4,selection=d,reference_geometry_x=[0])
        self.assertEqual(r[4],1/16)
        f=initial_forces(p,m,[-2],layers=2,sections=4,selection=d,reciprocals=r,
                         selected_torque=(8,0,0),reference_geometry_x=[0])
        # Outer node of sector zero has global index1: pi/2, not angle zero.
        self.assertAlmostEqual(f[1][1],1)
        self.assertAlmostEqual(f[1][2],0)


if __name__=='__main__': unittest.main()
