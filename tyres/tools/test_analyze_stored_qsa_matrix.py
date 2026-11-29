import unittest
from tyres.tools.analyze_stored_qsa_matrix import complete_pattern,conditioning
from tyres.reconstruction.qsa_compliance import pack_inverse_header

class StoredMatrixTests(unittest.TestCase):
    def test_inverse_preserves_pattern(self):
        matrix=complete_pattern([8.,.3,9.,.2,.4,.1,.5,6.,.7,.15,7.,.12])
        inv=conditioning(matrix)['inverse']
        restored=complete_pattern(pack_inverse_header(inv))
        for row,wanted in zip(restored,inv):
            for a,b in zip(row,wanted):self.assertAlmostEqual(a,b,places=15)
        self.assertLess(conditioning(matrix)['residual_max'],1e-14)

    def test_singular_not_plausible(self):
        self.assertEqual(conditioning(complete_pattern([0.]*12)),{'status':'singular'})

if __name__=='__main__':unittest.main()
