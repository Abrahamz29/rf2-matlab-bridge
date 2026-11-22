import unittest
from tyres.reconstruction.runtime_contact_geometry import prepare_contact_geometry, geometry_sample_pairs, profile_from_runtime52


class GeometryTests(unittest.TestCase):
    def fixture(self, **overrides):
        values = dict(axis_a=(1,0,0), axis_b=(0,1,0), axis_c=(0,0,1),
                      ring_center=(0,2,0), normal=(0,1,0), plane_constant=0,
                      geometry_pairs=((-1,0),(-.5,.5),(1,0)),
                      profile_float4=(.25,4,0,0), material_thickness_68=.1,
                      remaining_thickness_30=.1)
        values.update(overrides)
        return prepare_contact_geometry(**values)

    def test_three_depths_two_bristles_and_basis_signs(self):
        result = self.fixture()
        self.assertEqual(result.depths, (2.,0.,-6.))
        self.assertEqual(result.positive_depth_count, 1)
        self.assertEqual(result.projected_points, ((.25,0.,0.),(.25,0.,2.),(.25,0.,0.)))
        self.assertEqual(len(result.bristle_points), 2)
        self.assertEqual(result.tangent0, (1.,0.,0.))
        self.assertEqual(result.tangent1, (0.,0.,1.))

    def test_wear_applies_both_profile_derivatives(self):
        result = self.fixture(profile_float4=(.25,4.,.5,2.),
                              material_thickness_68=.5, remaining_thickness_30=.25)
        self.assertEqual(result.wear_depth,.25)
        self.assertEqual(result.lateral,.125)
        self.assertEqual(result.radial,3.5)
        self.assertEqual(result.depths,(1.5,-.25,-5.5))

    def test_rotated_world_plane_and_degenerate_axis(self):
        result = self.fixture(axis_a=(0,1,0), axis_b=(0,0,1), axis_c=(1,0,0),
                              ring_center=(0,0,2), normal=(0,0,1))
        self.assertEqual(result.depths,(2.,0.,-6.))
        self.assertEqual(result.tangent0,(0.,1.,0.))
        self.assertEqual(result.tangent1,(1.,0.,0.))
        self.assertTrue(all(point[2] == 0 for point in result.projected_points))
        degenerate = self.fixture(axis_a=(0,1,0))
        self.assertEqual(degenerate.tangent1,(0.,0.,0.))
        self.assertGreater(degenerate.tangent_norm,0)

    def test_float_storage_and_invalid_geometry(self):
        result = self.fixture(profile_float4=(.1,4,0,0))
        self.assertEqual(result.profile_float32[0],.10000000149011612)
        with self.assertRaises(ValueError):
            self.fixture(geometry_pairs=((1,0),(0,1)))

    def test_native_72_cell_samples(self):
        left,right,center = geometry_sample_pairs(0)
        self.assertEqual(center,(0.,1.))
        self.assertEqual(left[0],-right[0])
        self.assertEqual(left[1],right[1])
        self.assertLess(left[0],0.)
        self.assertAlmostEqual(geometry_sample_pairs(18)[2][0],1.)
        self.assertAlmostEqual(geometry_sample_pairs(18)[2][1],0.)
        for cell in range(72):
            for sine,cosine in geometry_sample_pairs(cell):
                self.assertAlmostEqual(sine*sine+cosine*cosine,1.)
        result = self.fixture(geometry_pairs=None,geometry_cell=0)
        self.assertEqual(result.directions[2],(0.,0.,1.))
        with self.assertRaises(ValueError): geometry_sample_pairs(72)

    def test_projection_preserves_native_preadded_world_point(self):
        # Cancellation makes the native Q+center before normal correction
        # observably different from adding the center last.
        result = self.fixture(ring_center=(2.**54,0,0), normal=(1e-16,1,0),
                              plane_constant=1., profile_float4=(-2.**54,0,0,0))
        self.assertEqual(result.depths,(1.,1.,1.))
        self.assertEqual(result.projected_points[0],(1e-16,1.,0.))

    def test_lookup_profile_mapping_separates_angular_cell_index(self):
        record = tuple(range(52))
        self.assertEqual(profile_from_runtime52(record,0),(24.,25.,26.,27.))
        self.assertEqual(profile_from_runtime52(record,6),(48.,49.,50.,51.))
        profile = (.25,4.,0.,0.)
        record = (0.,)*24 + profile*7
        result = self.fixture(profile_float4=profile_from_runtime52(record,6),
                              geometry_pairs=None, geometry_cell=71)
        self.assertEqual(result.profile_float32,profile)
        with self.assertRaises(ValueError): profile_from_runtime52(record,7)


if __name__ == '__main__':
    unittest.main()
