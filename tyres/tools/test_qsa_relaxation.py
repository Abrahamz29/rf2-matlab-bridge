import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from qsa_relaxation import relaxation_step,force_residual,synchronize_axisymmetric_neighbors,update_plane_load_control
class RelaxationTests(unittest.TestCase):
 def step(self,**kwargs):
  values=dict(positions=[(0,0,0)],velocities=[(0,0,0)],previous_forces=[(2,0,0)],forces=[(2,0,0)],masses=[2],step_factor=.5,time_scale=2,ramp=1)
  values.update(kwargs);return relaxation_step(**values)
 def test_constant_force(self):
  r=self.step();self.assertEqual(r.velocities,((1,0,0),));self.assertEqual(r.positions,((1,0,0),))
 def test_force_correction_and_history(self):
  r=self.step(previous_forces=[(0,0,0)])
  self.assertEqual(r.velocities[0][0],1.1)
  self.assertEqual(r.previous_forces_for_next_step,((2,0,0),))
 def test_damping(self):
  r=self.step(forces=[(0,0,0)],previous_forces=[(0,0,0)],velocities=[(2,0,0)],damping=.5)
  self.assertEqual(r.velocities[0][0],1)
 def test_ramp(self):
  self.assertEqual(self.step(ramp=0).effective_dt,.0002)
  self.assertEqual(self.step(ramp=.9999).ramp,1)
 def test_auto_damping_all_node_sample(self):
  r=self.step(auto_damping=True,damping_velocities=[(3,4,0)])
  self.assertEqual(r.damping,.9994-5*.001)
  self.assertEqual(self.step(auto_damping=True,axisymmetric=True,damping_velocities=[(3,4,0)]).damping,.99)
 def test_mass_validation(self):
  for mass in [0,-1,float('nan')]:
   with self.assertRaises(ValueError):self.step(masses=[mass])
 def test_residual(self):
  self.assertEqual(force_residual([(3,4,0),(0,0,2)]),7)
  self.assertEqual(force_residual([(3,4,0),(0,0,2)],axisymmetric=True,section_count=8),56)
 def test_operation_order(self):
  m=7.;dt=.123456789
  r=self.step(masses=[m],step_factor=dt,time_scale=1,velocities=[(.13,0,0)],damping=.993,previous_forces=[(.39,0,0)],forces=[(.17,0,0)])
  expected=.993*.13+(.17+(.17-.39)*.1)*((1/m)*dt)
  self.assertEqual(r.velocities[0][0],expected)
  self.assertEqual(r.positions[0][0],dt*expected)
 def test_axisymmetric_neighbor_sectors_only(self):
  p=[(2,3,0),(99,99,99),(88,88,88),(77,77,77)]
  v=[(4,5,0),(66,66,66),(55,55,55),(44,44,44)]
  a,b=synchronize_axisymmetric_neighbors(p,v,profile_count=1,layer_count=1,section_count=4)
  self.assertEqual(a[0],p[0]);self.assertEqual(a[2],p[2]);self.assertEqual(b[2],v[2])
  self.assertAlmostEqual(a[1][2],3);self.assertAlmostEqual(a[3][2],-3)
  self.assertAlmostEqual(b[1][2],5);self.assertAlmostEqual(b[3][2],-5)
 def test_plane_controller_contact_switch(self):
  self.assertEqual(update_plane_load_control(.1,0,5),.1)
  self.assertEqual(update_plane_load_control(.1,1000,0),.1+1000*3e-7)
  self.assertEqual(update_plane_load_control(.1,1000,500),.1+500*3e-9)
  self.assertEqual(update_plane_load_control(.1,1000,1500),.1-500*3e-9)
if __name__=='__main__':unittest.main()
