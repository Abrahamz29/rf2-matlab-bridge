import sys,math,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_pressure import pressure_quad,anchor_force,plane_penalty
class PressureTests(unittest.TestCase):
 def test_planar_quad(self):
  self.assertEqual(pressure_quad((0,0,0),(2,0,0),(2,3,0),(0,3,0),8),((0,0,12),)*4)
 def test_negative_pressure_and_translation(self):
  a=pressure_quad((0,0,0),(1,0,0),(1,1,0),(0,1,0),12)
  b=pressure_quad((5,7,9),(6,7,9),(6,8,9),(5,8,9),-12)
  self.assertEqual(b,tuple(tuple(-v for v in row) for row in a))
 def test_nonplanar_distinct_node_forces(self):
  actual=pressure_quad((0,0,0),(1,0,0),(1,1,1),(0,1,0),12)
  self.assertEqual(actual,((-1,-1,3),(-1,-2,3),(-2,-2,3),(-2,-1,3)))
 def test_accumulate(self):
  self.assertEqual(pressure_quad((0,0,0),(1,0,0),(1,1,0),(0,1,0),0,[(1,2,3)]*4),((1,2,3),)*4)
 def test_native_pressure_factor_multiplication(self):
  result=pressure_quad((0,0,0),(1,0,0),(0,1,0),(0,0,0),10)
  self.assertEqual(result[0][2],10*0.08333333333333333)
  self.assertNotEqual(result[0][2],10/12)
 def test_anchor_layers(self):
  self.assertEqual(anchor_force((0,0,0),(1,2),(3,4),layer_index=1,layer_count=3,section_index=0,section_count=4,stiffness=2),(4,6,0))
  force=anchor_force((0,0,0),(1,2),(3,4),layer_index=0,layer_count=1,section_index=1,section_count=4,stiffness=2)
  self.assertAlmostEqual(force[1],0);self.assertAlmostEqual(force[2],4)
 def test_plane_contact_and_release(self):
  self.assertEqual(plane_penalty((0,-.5,0),(0,1,0),0,100),((0,50,0),50))
  self.assertEqual(plane_penalty((0,0,0),(0,1,0),0,100,(1,2,3)),((1,2,3),0))
  self.assertEqual(plane_penalty((0,.5,0),(0,1,0),0,100),((0,0,0),0))
 def test_plane_no_normalization(self):
  self.assertEqual(plane_penalty((0,-1,0),(0,2,0),0,3),((0,12,0),6))
if __name__=='__main__':unittest.main()
