import sys,math,re,tempfile,json
from unittest.mock import patch
from build_runtime_table import main as build_main
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_table import *
from tgm_container_schema import inspect
class RuntimeTableTests(unittest.TestCase):
 def test_equal_arc_cells(self):
  samples=select_seven_nodes([(i,0) for i in range(10)],1,8)
  self.assertEqual([(s.index,s.fraction) for s in samples],[(i,.5) for i in range(1,8)])
 def test_angles(self):
  self.assertEqual(angle_crossing(-1,1,0),.5)
  self.assertEqual(angle_crossing(0,0,0),.5)
  self.assertEqual(angle_crossing(.1,.2,0),-1)
 def test_zero_normal_fallback_and_scale(self):
  row=transform_record([0]*24,[(1,2,0,0),(3,4,0,0)],[NodeSample(0,.5)]*7,coordinate_scales=(2,3))
  self.assertEqual(row[24:28],[4,9,0,-1])
 def test_inertia_adjustments(self):
  row=transform_record([0]*24,[(0,0,0,-1)]*2,[NodeSample(0,.5)]*7,inertia_override=(2,3,4),source_inertia=(1,1,2),source_header012=(10,20,30),inertia_multipliers=(2,1,.5))
  self.assertEqual(row[:3],[40,60,30]);self.assertEqual(row[5:8],[4,3,2])
 def test_real_r1(self):
  p=Path(__file__).resolve().parents[1]/'cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
  if not p.exists():self.skipTest('Local R1 unavailable')
  text=p.read_text();geometry=[tuple(float(v) for v in values.split(',')[:2]) for values in re.findall(r'^Geometry=\(([^)]+)\)',text,re.M)]
  angle=float(re.search(r'^RealtimeCamberLimit=(.*)',text,re.M).group(1))*math.pi/180
  left,right=find_tread_crossings(geometry,angle)
  self.assertAlmostEqual(left,18.326270483305116);self.assertAlmostEqual(right,49.673729516694884)
  samples=samples_from_geometry(geometry,angle)
  table=build_runtime_table(inspect(p)['lookup']['records'],samples)
  self.assertEqual(len(table),60)
  for row in table:
   self.assertEqual(len(row),52)
   for start in range(24,52,4):
    self.assertAlmostEqual(row[start+2]**2+row[start+3]**2,1,places=6)
   self.assertAlmostEqual(row[24],-row[48],places=6)
  self.assertAlmostEqual(table[0][37],-.2872287333011627,places=7)
 def test_builder_source_guard(self):
  with tempfile.TemporaryDirectory() as temp:
   source=Path(temp)/'source.tgm';source.write_text('unchanged')
   with patch('sys.argv',['build',str(source),'--out',str(source)]),self.assertRaisesRegex(ValueError,'overwrite'):
    build_main()
   self.assertEqual(source.read_text(),'unchanged')
 def test_builder_rejects_malformed_geometry(self):
  p=Path(__file__).resolve().parents[1]/'cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
  if not p.exists():self.skipTest('Local R1 unavailable')
  with tempfile.TemporaryDirectory() as temp:
   source=Path(temp)/'bad.tgm';out=Path(temp)/'out.json'
   source.write_text(re.sub(r'(Geometry=\([^)]*)\)',r'\1,123)',p.read_text(),count=1))
   with patch('sys.argv',['build',str(source),'--out',str(out)]),self.assertRaises(ValueError):build_main()
   self.assertFalse(out.exists())
 def test_invalid_edges(self):
  with self.assertRaises(ValueError):select_seven_nodes([(0,0),(0,0),(1,0)],.2,1.8)
  with self.assertRaises(ValueError):select_seven_nodes([(0,0),(1,0)],.8,.2)
  with self.assertRaises(ValueError):transform_record([0]*24,[(0,0,0,0)]*2,[NodeSample(2,.5)]*7)
if __name__=='__main__':unittest.main()
