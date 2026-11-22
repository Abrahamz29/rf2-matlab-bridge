from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_sector_mass import sector_removed_mass


class SectorMassTests(unittest.TestCase):
    def fixture(self):
        return list(range(10)),[dict(zip(('68','a0','a8','b0'),(.01,2.,3.,4.))) for _ in range(7)],[[.01]*7 for _ in range(72)],[(0.,1.)]*72

    def test_unworn_zero(self):
        r=sector_removed_mass(*self.fixture())
        self.assertEqual(r.fields_18_48,(0.,)*7)
        self.assertEqual(len(r.contributions),63)

    def test_single_particle_mass_first_moment_inertia(self):
        c,m,t,p=self.fixture();m[0]['68']=1.;t[0][0]=.5
        for cell in range(1,72):t[cell][0]=1.
        r=sector_removed_mass(c,m,t,p)
        self.assertEqual(r.fields_18_48,(1.,3.,0.,4.,16.,25.,9.))

    def test_rotation_swaps_lateral_diagonal(self):
        c,m,t,p=self.fixture();m[0]['68']=1.;t[0][0]=.5
        for cell in range(1,72):t[cell][0]=1.
        p[0]=(1.,0.)
        self.assertEqual(sector_removed_mass(c,m,t,p).fields_18_48,(1.,3.,4.,0.,16.,9.,25.))

    def test_boundary_is_not_accumulated(self):
        c,m,t,p=self.fixture();t[9]=[0.]*7
        self.assertEqual(sector_removed_mass(c,m,t,p).fields_18_48,(0.,)*7)

    def test_signed_native_difference_preserved(self):
        c,m,t,p=self.fixture();m[0]['68']=1.;t[0][0]=1.5
        for cell in range(1,72):t[cell][0]=1.
        self.assertEqual(sector_removed_mass(c,m,t,p).fields_18_48,(-1.,-3.,0.,-4.,-16.,-25.,-9.))

    def test_invalid_shape_and_nonfinite(self):
        c,m,t,p=self.fixture()
        with self.assertRaises(ValueError):sector_removed_mass(c[:9],m,t,p)
        p[0]=(float('nan'),1.)
        with self.assertRaises(ValueError):sector_removed_mass(c,m,t,p)


if __name__=='__main__':unittest.main()
