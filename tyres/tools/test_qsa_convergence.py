import math,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_convergence import completion_metric
class ConvergenceTests(unittest.TestCase):
 def test_full_error_and_progress(self):
  r=completion_metric([(3,4,0),(0,0,1)],total_mass=2,full_state_count=2)
  self.assertEqual(r.active_force_sum,6);self.assertEqual(r.maximum_force_norm,5)
  self.assertEqual(r.mean_force_norm,3);self.assertEqual(r.combined_error,8)
  self.assertEqual(r.threshold,.01);self.assertEqual(r.progress_percent,math.sqrt(.01/8)*100)
  self.assertFalse(r.complete)
 def test_axisym_uses_full_denominator(self):
  r=completion_metric([(3,4,0),(0,0,1)],total_mass=2,full_state_count=16,section_count=8,axisymmetric=True)
  self.assertEqual(r.scaled_force_sum,48);self.assertEqual(r.maximum_force_norm,5)
  self.assertEqual(r.mean_force_norm,3);self.assertEqual(r.combined_error,8)
  self.assertEqual(r.threshold,.0001)
 def test_replicated_full_matches_axisym_error_not_threshold(self):
  a=completion_metric([(3,4,0)],total_mass=2,full_state_count=3,section_count=3,axisymmetric=True)
  b=completion_metric([(3,4,0)]*3,total_mass=2,full_state_count=3,section_count=3)
  self.assertEqual(a.combined_error,b.combined_error)
  self.assertAlmostEqual(b.progress_percent,a.progress_percent*10,places=14)
 def test_complete_and_equality(self):
  r=completion_metric([(0,0,0)],total_mass=0,full_state_count=1)
  self.assertEqual(r.progress_percent,100);self.assertTrue(r.complete)
  r=completion_metric([(.004,0,0)],total_mass=0,full_state_count=1)
  self.assertEqual(r.combined_error,r.threshold);self.assertTrue(r.complete)
 def test_invalid_count_and_inputs(self):
  for count in [0,1,9]:
   with self.assertRaises(ValueError):completion_metric([(0,0,0)],total_mass=2,full_state_count=count,section_count=8,axisymmetric=True)
  with self.assertRaises(ValueError):completion_metric([(float('nan'),0,0)],total_mass=2,full_state_count=1)
if __name__=='__main__':unittest.main()
