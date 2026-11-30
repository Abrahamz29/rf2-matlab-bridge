import math
import unittest
from tyres.reconstruction.qsa_bulk import (initialize_tetra,initialize_hex,hex_force_step,
    linear_tetra_forces,tetra_force_step,geometry_map,polar_rotation,update_rotation,TETRAHEDRA,
    hex_mass_contributions,update_hex_rotations)


P=((0.,0.,0.),(1.,0.,0.),(0.,1.,0.),(0.,0.,1.))
REF=tuple(tuple(x-.25 for x in point) for point in P)


class BulkTests(unittest.TestCase):
    def test_native_captured_centroid_grouping(self):
        # Idle-verified R1 snapshot, cell0/tetra1. Reverse-left-association
        # changes gradients despite identical rotation and geometry-map outputs.
        p=((.075578241033771,-.20329226720151722,-0.),(.08893,-.19012,-0.),
           (.090401,-.197036,-0.),(.090401,-.19694781304741235,-.005894423792153594))
        expected=(-4.076583494653412e-05,-8.670697398257934e-06,-1.2972300725641448e-07,
                  -3.6877090242693336e-05,8.737162311589817e-05,1.3071739421728173e-06,
                  7.764292518922746e-05,-7.870092571764023e-05,.00011053971912895484,
                  -1.1117307432712692e-21,-8.470329472543003e-22,-.00011171717006387122)
        self.assertEqual(tuple(x for row in initialize_tetra(p,120,.25).gradients for x in row),expected)

    def test_native_simple_record(self):
        r=initialize_tetra(P,120,.25)
        self.assertEqual(r.gradients,((-1,-1,-1),(1,0,0),(0,1,0),(0,0,1)))
        self.assertEqual(r.geometry_map,r.gradients)
        self.assertEqual((r.lambda_scaled,r.mu_scaled),(-8,-8))
        self.assertEqual(r.rotation,(1,0,0,0,1,0,0,0,1))

    def test_axial_and_shear_force(self):
        r=initialize_tetra(P,120,.25)
        f=linear_tetra_forces(((0,0,0),(.1,0,0),(0,0,0),(0,0,0)),r.gradients,-8,-8)
        expected=((2.4,.8,.8),(-2.4,0,0),(0,-.8,0),(0,0,-.8))
        for row,want in zip(f,expected):
            for x,y in zip(row,want): self.assertAlmostEqual(x,y)
        shear=linear_tetra_forces(((0,0,0),(0,0,0),(.1,0,0),(0,0,0)),r.gradients,-8,-8)
        self.assertEqual(shear,((.8,.8,0),(0,-.8,0),(-.8,0,0),(0,0,0)))

    def test_rigid_translation_and_rotation(self):
        r=initialize_tetra(P,120,.25)
        p=tuple((-y+3,x+4,z+5) for x,y,z in P)
        rotation=update_rotation(p,r.geometry_map)
        f=tetra_force_step(p,REF,rotation,r.gradients,r.lambda_scaled,r.mu_scaled)
        self.assertEqual(f.forces,((0.,0.,0.),)*4)

    def test_polar_stretch_and_singular_guards(self):
        r=polar_rotation((2,0,0,0,3,0,0,0,4))
        for i,v in enumerate(r): self.assertAlmostEqual(v,1 if i in (0,4,8) else 0,places=6)
        self.assertIsNone(geometry_map(((0,0,0),)*4))
        with self.assertRaises(ValueError): initialize_tetra(((0,0,0),)*4,120,.25)
        base=initialize_tetra(P,120,.25)
        with self.assertRaises(NotImplementedError): update_rotation(tuple((-x,y,z) for x,y,z in P),base.geometry_map)
        for huge in ((1e308,)*9,(1e-300,0,0,0,1e-300,0,0,0,1e-300)):
            with self.assertRaises(ValueError): polar_rotation(huge)
        with self.assertRaises(RuntimeError): polar_rotation((2,0,0,0,3,0,0,0,4),max_iterations=0)

    def test_native_first_fy_rotation_norm_order(self):
        # R1 first-Fy cell 869/tetra 9, native post-bulk packet PID 30060.
        # The first norm must sum a[0]²..a[8]², unlike a[8]²+a[0]²..a[7]².
        deformation=(1.0007352943825765,4.440892098500626e-15,-1.7763568394002505e-15,
                     -9.312792953690888e-16,1.0007352943825936,-7.105427357601002e-15,
                     -1.0223091900413162e-15,5.329070518200751e-15,1.0007352943825794)
        native=(1.0,2.6841120843969787e-15,-3.7674680487018726e-16,
                -2.684112084396973e-15,0.9999999999999999,-6.212680788616209e-15,
                3.767468048701833e-16,6.212680788616202e-15,0.9999999999999999)
        self.assertEqual(polar_rotation(deformation),native)

    def test_thermal_scale_native_gradient_and_mapping(self):
        r=initialize_tetra(P,120,.25,2)
        self.assertEqual(r.gradients,((-4,-4,-4),(4,0,0),(0,4,0),(0,0,4)))
        self.assertEqual(r.geometry_map,((-.5,-.5,-.5),(.5,0,0),(0,.5,0),(0,0,.5)))
        self.assertEqual(r.lambda_scaled,-8)

    def test_ten_tet_hex_preserves_initial_force_and_half_modulus(self):
        h=tuple((x,-y,z) for z in (0.,1.) for y in (0.,1.) for x in (0.,1.))
        records=initialize_hex(h,120,.25)
        self.assertEqual(len(records),10)
        self.assertEqual(records[0],initialize_tetra([h[i] for i in TETRAHEDRA[0]],60,.25))
        old=tuple((float(i),-float(i),1.) for i in range(8))
        self.assertEqual(hex_force_step(h,h,1,records,old),old)
        stretched=tuple((x*1.1,y,z) for x,y,z in h)
        f=hex_force_step(stretched,h,1,records)
        for c in range(3): self.assertAlmostEqual(sum(row[c] for row in f),0,places=12)
        self.assertLess(sum(force[0] for point,force in zip(h,f) if point[0]==1),0)

    def test_native_mass_signed_orientation_and_rotation_refresh(self):
        h=tuple((x,-y,z) for z in (0.,1.) for y in (0.,1.) for x in (0.,1.))
        mass,volume=hex_mass_contributions(h,1000)
        self.assertAlmostEqual(sum(volume),1)
        self.assertAlmostEqual(sum(mass),1000)
        reversed_h=tuple((x,-y,z) for x,y,z in h)
        opposite,_=hex_mass_contributions(reversed_h,1000)
        self.assertAlmostEqual(sum(opposite),-1000)
        records=initialize_hex(h,120,.25)
        rotated=tuple((-y,x,z) for x,y,z in h)
        updated=update_hex_rotations(rotated,records)
        force=hex_force_step(rotated,h,1,updated)
        for row in force:
            for value in row: self.assertAlmostEqual(value,0,places=12)


if __name__=='__main__': unittest.main()
