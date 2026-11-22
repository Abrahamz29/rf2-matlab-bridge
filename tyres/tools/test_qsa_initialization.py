import sys,math,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_initialization import build_mesh,surface_quads,finalize_link
class InitializationTests(unittest.TestCase):
 def test_mesh_index_and_stencil(self):
  mesh=build_mesh([(0,1),(1,1),(2,1)],[(0,2),(1,2),(2,2)],section_count=4,layer_count=2)
  self.assertEqual(len(mesh),24)
  self.assertEqual(mesh[1].neighbors,(7,8,2,20,19,18,0,6))
  self.assertEqual(mesh[0].neighbors,(6,7,1,19,18,None,None,None))
  self.assertEqual(mesh[2].neighbors,(8,None,None,None,20,19,1,7))
  self.assertEqual(mesh[4].position,(1,2,0))
  self.assertAlmostEqual(mesh[10].position[1],0)
  self.assertEqual(mesh[10].position[2],2)
 def test_reciprocal_and_quads(self):
  mesh=build_mesh([(0,1),(1,1)],[(0,2),(1,2)],section_count=5,layer_count=2)
  for i,node in enumerate(mesh):
   for slot,j in enumerate(node.neighbors):
    if j is not None:self.assertEqual(mesh[j].neighbors[(slot+4)%8],i)
  self.assertEqual(len(surface_quads(mesh)),10)
  self.assertEqual(surface_quads(mesh)[0],(0,4,5,1))
 def test_coefficient_finalization(self):
  link=finalize_link(50,50,20,30,2,2,1,2,1,1,8,8)
  self.assertEqual(link.tension_stiffness,100);self.assertEqual(link.compression_stiffness,50)
  self.assertEqual(link.reduced_mass,1);self.assertEqual(link.damping,20)
  self.assertEqual(link.rest_length_a,2);self.assertEqual(link.rest_length_b,4)
  self.assertFalse(link.bypass_transition)
 def test_equal_stiffness_and_zero_sum(self):
  link=finalize_link(1,2,2,1,1,1,1,1,0,0,0,0)
  self.assertTrue(link.bypass_transition);self.assertEqual(link.rest_length_a,1)
 def test_invalid(self):
  with self.assertRaises(ValueError):build_mesh([(0,1),(1,1)],[(0,2),(1,2)],section_count=0,layer_count=2)
  with self.assertRaises(ValueError):finalize_link(1,1,1,1,0,1,1,1,0,0,0,0)
if __name__=='__main__':unittest.main()
