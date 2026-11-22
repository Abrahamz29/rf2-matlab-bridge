import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_material import MaterialTable
class MaterialTests(unittest.TestCase):
 def test_six_fields(self):
  result=MaterialTable([(200,1,2,3,4,5,6),(400,3,6,9,12,15,18)]).sample(250)
  self.assertEqual(result.values,(1.5,3,4.5,6,7.5,9));self.assertEqual(result.interval,0);self.assertEqual(result.fraction,.25)
 def test_empty_and_single(self):
  self.assertEqual(MaterialTable([]).sample(300).values,(0,)*6)
  self.assertEqual(MaterialTable([(100,1,2,3,4,5,6)]).sample(-100).values,(1,2,3,4,5,6))
 def test_boundaries_and_custom_extrapolation(self):
  rows=[(100,1,1,1,1,1,1),(200,2,2,2,2,2,2)]
  self.assertEqual(MaterialTable(rows).sample(300).values,(2,)*6)
  self.assertEqual(MaterialTable(rows).sample(0).values,(1,)*6)
  self.assertEqual(MaterialTable(rows,high_scale=.5,high_max=3).sample(300).values,(2.5,)*6)
 def test_reference_temperature(self):
  table=MaterialTable([(273.15,0,0,0,0,0,0),(373.15,100,100,100,100,100,100)])
  ref,current=table.reference_and_current(323.15)
  self.assertEqual(ref.values,(25,)*6);self.assertEqual(current.values,(50,)*6)
 def test_invalid(self):
  for rows in [[(100,1)],[(100,1,1,1,1,1,float('nan'))],[(200,1,1,1,1,1,1),(100,1,1,1,1,1,1)]]:
   with self.assertRaises(ValueError):MaterialTable(rows)
if __name__=='__main__':unittest.main()
