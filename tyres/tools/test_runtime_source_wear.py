import unittest
from types import SimpleNamespace as S
from tyres.reconstruction.runtime_source_wear import extend_native_table,source_wear_tables,DEFAULT_ABRASION
class WearSourceTests(unittest.TestCase):
    def test_distinct_tail_rules(self):
        self.assertEqual(extend_native_table((3.,2.),linear=True)[:5],(3.,2.,1.,0.,-1.))
        self.assertEqual(extend_native_table((3.,2.),linear=False)[:5],(3.,2.,2.,2.,2.))
        self.assertEqual(extend_native_table((3.,),linear=True),(3.,)*32)
    def test_constructor_defaults_and_explicit_scale(self):
        class Model:
            sha256='test';sections=()
            def require_valid(self):return self
        r=source_wear_tables(Model(),initializer_wear_scale=2.)
        self.assertEqual(r['runtime_fields'],{'0xa48':-8.,'0xa50':1.})
        self.assertEqual(r['abrasion_table'],(2.*DEFAULT_ABRASION,)*32)
        self.assertEqual(r['wear_grip_table'],(1.,)*32)
    def test_reject_oversize_or_nonfinite(self):
        with self.assertRaises(ValueError):extend_native_table((1.,)*33,linear=True)
        with self.assertRaises(ValueError):extend_native_table((float('nan'),),linear=False)
if __name__=='__main__':unittest.main()
