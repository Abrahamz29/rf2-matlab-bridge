import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_links import axial_force,link_force,accumulate_link

class LinkTests(unittest.TestCase):
    def test_tension_compression(self):
        self.assertEqual(axial_force(.2,1,100,20),20)
        self.assertEqual(axial_force(-.2,1,100,20),-4)

    def test_transition_continuity(self):
        for boundary in (-.1,.1):
            args=dict(rest_length=1,tension_stiffness=100,compression_stiffness=20,
                      tension_fraction=.1,compression_fraction=-.1,blend=.5)
            center=axial_force(boundary,**args)
            self.assertAlmostEqual(axial_force(boundary-1e-10,**args),center,places=7)
            self.assertAlmostEqual(axial_force(boundary+1e-10,**args),center,places=7)
        self.assertEqual(axial_force(0,**args),0)

    def test_action_reaction_and_damping(self):
        a,b=link_force((0,0,0),(2,0,0),(0,0,0),(3,0,0),rest_length=1,
                       tension_stiffness=100,compression_stiffness=20,damping=2)
        self.assertEqual(a,(106,0,0));self.assertEqual(b,(-106,0,0))

    def test_rigid_translation(self):
        a,b=link_force((3,4,5),(3,5,5),(2,3,4),(2,3,4),rest_length=1,
                       tension_stiffness=100,compression_stiffness=20,damping=2)
        self.assertEqual(a,(0,0,0));self.assertEqual(b,(0,0,0))

    def test_invalid(self):
        with self.assertRaises(ValueError):axial_force(0,0,1,1)
        with self.assertRaises(ValueError):axial_force(0,1,1,1,compression_fraction=.1)

    def test_native_sequential_accumulation(self):
        args=dict(rest_length=2,tension_stiffness=1e16,compression_stiffness=1e16,damping=1)
        a,b=accumulate_link((0,0,0),(1,0,0),(0,0,0),(1,0,0),
                            (1e16,0,0),(0,0,0),**args)
        self.assertEqual(a,(1,0,0))
        self.assertEqual(b,(1e16,0,0))
        combined,_=link_force((0,0,0),(1,0,0),(0,0,0),(1,0,0),**args)
        self.assertEqual(1e16+combined[0],0)

if __name__=='__main__':unittest.main()
