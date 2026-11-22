import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from lookup_runtime import Axis,corners,f32,interpolate_runtime52,interpolate_coefficients,evaluate_cubic
class RuntimeTests(unittest.TestCase):
 def test_axis_boundaries(self):
  a=Axis((0,2,5))
  self.assertEqual(a.interval(-1),(0,0))
  self.assertEqual(a.interval(2),(1,0))
  self.assertEqual(a.interval(5),(1,1))
  self.assertEqual(a.interval(7),(1,1))
  self.assertEqual(Axis((2,)).interval(100),(-1,0))
 def test_extrapolation(self):
  a=Axis((0,2),low_scale=.5,low_min=-2,high_scale=2,high_max=3)
  self.assertEqual(a.interval(-2),(0,-.5))
  self.assertEqual(a.interval(-100),(0,-2))
  self.assertEqual(a.interval(3),(0,2))
  self.assertEqual(a.interval(100),(0,3))
 def test_affine_grid(self):
  axes=[Axis((0,1))]*3
  table=[[float(100*p+10*t+r)]*52 for p in range(2) for t in range(2) for r in range(2)]
  self.assertEqual(corners(axes,(.5,.5,.5))[0],list(range(8)))
  self.assertEqual(interpolate_runtime52(table,axes,(.5,.5,.5)),[55.5]*52)
  self.assertEqual(interpolate_coefficients(table,axes,(.5,.5,.5)),[55.5]*4)
 def test_singleton_and_float_conversion(self):
  axes=[Axis((0,))]*3
  value=1+2**-24
  self.assertEqual(interpolate_runtime52([[value]*52],axes,(1,2,3)),[1]*52)
  self.assertEqual(interpolate_coefficients([[value]*52],axes,(1,2,3)),[1]*4)
 def test_native_accumulation_order_and_precision(self):
  axes=[Axis((0,1))]*3
  values=[2**27,8,-2**27,0,0,0,0,0]
  table=[[v]*52 for v in values]
  # Float32: 2**24 + 1 rounds to 2**24, then cancellation gives zero.
  self.assertEqual(interpolate_runtime52(table,axes,(.5,.5,.5)),[0]*52)
  # Coefficient path accumulates in double, preserving the unit contribution.
  self.assertEqual(interpolate_coefficients(table,axes,(.5,.5,.5)),[1]*4)
 def test_cubic(self):self.assertEqual(evaluate_cubic([1,2,3,4],2),49)
 def test_invalid(self):
  for values in [(),(1,1),(2,1)]:
   with self.assertRaises(ValueError):Axis(values)
  with self.assertRaises(ValueError):interpolate_runtime52([[0]*24],[Axis((0,))]*3,(0,0,0))
if __name__=='__main__':unittest.main()
