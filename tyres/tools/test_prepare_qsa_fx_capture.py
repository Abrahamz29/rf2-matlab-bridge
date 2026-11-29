import unittest
from tyres.tools.prepare_qsa_fx_capture import prepare_plan, EXPECTED_EXE

class FxPreparationTests(unittest.TestCase):
    def test_opt_in_identity_and_address_gates(self):
        with self.assertRaises(ValueError):prepare_plan(EXPECTED_EXE,0x140000000,0x200000)
        with self.assertRaises(ValueError):prepare_plan('wrong',0x140000000,0x200000,opt_in=True)
        with self.assertRaises(ValueError):prepare_plan(EXPECTED_EXE,0x140000000,3,opt_in=True)

    def test_exact_points_and_bounded_fields(self):
        p=prepare_plan(EXPECTED_EXE,0x7ff600000000,0x200000,opt_in=True)
        points={h['name']:h for h in p['hooks']}
        self.assertEqual(points['fx_matrix_written']['loaded_va'],hex(0x7ff600000000+0x9a1088))
        self.assertEqual(points['header_written']['preferred_va'],'0x1409a147b')
        self.assertEqual(p['fixed_ranges'][1],{'label':'matrix_36_f64','address':hex(0x200000+0x2b8),'size':288})
        self.assertEqual(p['event_bounds']['solve_returned'],6)
        self.assertEqual(len(p['evidence_asm_sha256']),64)

if __name__=='__main__':unittest.main()
