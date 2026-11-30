import unittest
from pathlib import Path
from tgm_container_schema import native_bytes,checksum,patch_checksum,patch_d_samples,compact_legacy,inspect
class ContainerTests(unittest.TestCase):
 def test_native_word_order(self):
  self.assertEqual(native_bytes(bytes.fromhex('12345678abcdef01')),bytes.fromhex('7856341201efcdab'))
 def test_checksum_vector(self):
  self.assertEqual(checksum(bytes.fromhex('01000200')),0x3b91+2*(0x3b91+13))
 def test_patch_checksum_vector(self):
  self.assertEqual(patch_checksum(b''),0x213)
  self.assertEqual(patch_checksum(bytes.fromhex('01000200')),0x213+0x1e95+2*(0x1e95+0x11))
  with self.assertRaises(ValueError):patch_checksum(b'x')
 def test_v1103_accepts_legacy_and_current_patch_d_shapes(self):
  self.assertEqual(patch_d_samples(69*12*7,69,'1.103'),7)
  self.assertEqual(patch_d_samples(69*12*13,69,'1.103'),13)
  self.assertIsNone(patch_d_samples(69*12*7,69,'1.104'))
  self.assertIsNone(patch_d_samples(69*12*8,69,'1.103'))
 def test_legacy_compaction(self):
  source=bytes(192)+b'A'*32+b'B'*288
  self.assertEqual(compact_legacy(source,1,1,1.104),bytes(192)+b'A'*32)
  with self.assertRaises(ValueError):compact_legacy(source[:-1],1,1,1.104)
 def test_real_primary_is_inconsistent(self):
  p=Path(__file__).resolve().parents[1]/'input/tgm/G_9.2-20.0-13x10_Soft_Slick_1975.tgm'
  r=inspect(p)
  self.assertFalse(r['lookup']['length_matches'])
  self.assertEqual(r['lookup']['checksum_stored'],r['lookup']['checksum_computed'])
  self.assertEqual(len(r['patch_cases']),11)
  self.assertTrue(all(case['checksum_matches'] for case in r['patch_cases']))
  self.assertEqual(r['patch_cases'][0]['d_words'],13260)
 def test_real_r1(self):
  root=Path(__file__).resolve().parents[1]
  p=root/'cache/tgm/BFGoodrich_g-ForceR1_205-50-R15x7__df045992c91e.tgm'
  if not p.exists():self.skipTest('Local R1 reference cache unavailable')
  r=inspect(p);lookup=r['lookup']
  self.assertTrue(lookup['length_matches'])
  self.assertEqual(lookup['actual_bytes'],144000)
  self.assertEqual(lookup['checksum_computed'],-539184238)
  self.assertEqual(lookup['checksum_stored'],lookup['checksum_computed'])
  self.assertEqual(len(lookup['records']),60)
  self.assertTrue(all(len(row['header_f64'])==24 and len(row['node_f64x4'])==69 for row in lookup['records']))
  self.assertEqual([case['name'] for case in r['patch_cases']],['MID','LGP','HGP','LCT','HCT','LRS','HRS','NFX','PFX','NFZ','PFZ'])
  self.assertTrue(all(case['checksum_matches'] for case in r['patch_cases']))
  self.assertTrue(all(case['r_bytes']==128 and case['d_words']==5796 and case['d_length_matches'] for case in r['patch_cases']))
  self.assertTrue(all(case['d_samples_per_row']==7 and case['d_runtime_words']==10764 for case in r['patch_cases']))
 def test_real_legacy_sport(self):
  root=Path(__file__).resolve().parents[1]
  p=root/'cache/tgm/BFGoodrich_g-ForceSport_195-55-R15x7__c42149d61e12.tgm'
  if not p.exists():self.skipTest('Local legacy Sport reference cache unavailable')
  r=inspect(p);lookup=r['lookup']
  self.assertTrue(lookup['length_matches'])
  self.assertEqual(lookup['checksum_computed'],1100694750)
  self.assertTrue(lookup['checksum_matches'])
  self.assertEqual(lookup['checksum_scope'],'compact record stream')
  self.assertEqual(lookup['actual_bytes'],952320)
  self.assertEqual(len(lookup['records']),60)
  self.assertEqual(len(lookup['records'][0]['node_f64x4']),49)
  self.assertEqual(lookup['records'][1]['source_byte_offset'],192+49*320)
  self.assertEqual(lookup['records'][1]['compact_byte_offset'],192+49*32)
 def test_second_legacy_checksum_uses_compact_stream(self):
  root=Path(__file__).resolve().parents[1]
  p=root/'cache/tgm/BFGoodrich_g-ForceSport_225-50-R16x7__aad9761f6030.tgm'
  if not p.exists():self.skipTest('Second local legacy Sport reference cache unavailable')
  lookup=inspect(p)['lookup']
  self.assertEqual(lookup['checksum_stored'],219091227)
  self.assertEqual(lookup['checksum_computed'],219091227)
  self.assertTrue(lookup['checksum_matches'])
 def test_legacy_hex_uint32_storage(self):
  # Reader sscanf("%8x", uint32*) stores the integer natively, not raw hex bytes.
  from tgm_lookup_extract import decode_lookup_data
  raw=decode_lookup_data(['Bin=12345678abcdef01'])['payload']
  self.assertEqual(native_bytes(raw),bytes.fromhex('7856341201efcdab'))
if __name__=='__main__':unittest.main()
