import unittest
from tyres.reconstruction.runtime_source_thermal import depth_coefficients

class ThermalSourceTests(unittest.TestCase):
    def test_unit_geometry_capacity_and_depth_chain(self):
        r=depth_coefficients({hex(i*8):1. for i in range(31)},(1.,.35,.85))
        self.assertEqual(r['capacities'],(1.,.5,.5,1.,1.))
        self.assertEqual(r['fields'],{'0xf8':1.,'0x100':1.,'0x108':1.,'0x110':.35,'0x118':.85,
            '0x178':1.,'0x180':2.,'0x188':2.,'0x190':2.,'0x198':2.,'0x1a0':1.,'0x1a8':1.,'0x1b0':1.})
    def test_only_proven_transfer_fields_are_capped(self):
        f={hex(i*8):1. for i in range(31)};f['0xd0']=100.;f['0xf0']=100.
        r=depth_coefficients(f,(1.,1.,1.))['fields']
        self.assertEqual(r['0x178'],23.4375);self.assertEqual(r['0x1b0'],23.4375)
        self.assertEqual(r['0x180'],200.);self.assertEqual(r['0x188'],200.)

if __name__=='__main__':unittest.main()
