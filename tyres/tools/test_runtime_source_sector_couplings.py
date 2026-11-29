import unittest
from tyres.reconstruction.runtime_source_thermal import depth_coefficients
from tyres.reconstruction.runtime_source_sector_couplings import source_sector_couplings
class SectorCouplingTests(unittest.TestCase):
    def test_uniform_material_and_boundary_halving(self):
        inputs={hex(i*8):1. for i in range(31)}
        p=depth_coefficients(inputs,(1.,1.,1.))
        r=source_sector_couplings({'materials':[dict(prepared_inputs=inputs,**p) for _ in range(9)]})
        for i,row in enumerate(r):
            self.assertEqual(row['fields']['0x160'],5.)
            self.assertEqual(row['fields']['0x168'],2.5 if i==0 else 5.)
            self.assertEqual(row['fields']['0x170'],2.5 if i==8 else 5.)
    def test_nine_groups_required(self):
        with self.assertRaises(ValueError):source_sector_couplings({'materials':[]})
if __name__=='__main__':unittest.main()
