import sys,math,re,tempfile,json,hashlib,struct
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
 def test_full_r1_prepared_table_matches_retained_native(self):
  root=Path(__file__).resolve().parents[2]
  tgm=root/'tyres/cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
  manifest=root/'tyres/output/reconstruction/r1-native-admitted-linked-20261129/manifest.json'
  if not tgm.exists() or not manifest.exists():
   self.skipTest('Local R1 native table fixture unavailable')
  self.assertEqual(hashlib.sha256(manifest.read_bytes()).hexdigest(),
                   '8b01179ca1f27b5fa7e5b2f30e350dcb8b72f7ef51e44b6f1e6065e390a7baff')
  captured=json.loads(manifest.read_text(encoding='utf-8'))
  self.assertEqual(captured['source_sha256'],
                   '0a4ef600332836a269c0ccdb2a293f018bc3d9ed3d3e48ac07584edb4e938460')
  self.assertEqual(hashlib.sha256(tgm.read_bytes()).hexdigest(),captured['tgm_sha256'])
  with tempfile.TemporaryDirectory() as temp:
   out=Path(temp)/'runtime52.json'
   with patch('sys.argv',['build',str(tgm),'--out',str(out)]):build_main()
   generated=json.loads(out.read_text(encoding='utf-8'))
  self.assertEqual(generated['source_sha256'],captured['tgm_sha256'])
  table=generated['table']
  self.assertEqual((len(table),{len(row) for row in table}),(60,{52}))
  def packed(rows):
   return b''.join(struct.pack('<f',value) for row in rows for value in row)
  expected_hash='5d67224e44ae3380a66e39876ebee5646e3d008f01aa671c243ec0ba548b3518'
  source_bytes=packed(table)
  self.assertEqual(hashlib.sha256(source_bytes).hexdigest(),expected_hash)
  for phase in ('gas_enter','gas_leave'):
   native=captured['replay_inputs']['decoded'][phase]['volume']['table']
   self.assertEqual((len(native),{len(row) for row in native}),(60,{52}))
   self.assertEqual(packed(native),source_bytes)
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
