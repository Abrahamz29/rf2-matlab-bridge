import unittest
from tyres.reconstruction.runtime_contact_friction import contact_friction_inputs,normalized_terrain_channels
from tyres.reconstruction.runtime_friction import mix_coefficients


class ContactFrictionTests(unittest.TestCase):
    def test_fixed_point_vertex_and_unsigned_weight_wrap(self):
        args=dict(center_offset=(0.,0.,0.),center_depth=0.,normal=(0.,1.,0.),ring_center=(0.,0.,0.),
                  origin_xz=(0.,0.),coefficients=(0.,0.,0.,0.),
                  vertex_rgba=((255,0,255,0),(0,255,0,255),(0,0,0,0)))
        self.assertEqual(normalized_terrain_channels(**args)['channels'],(1.,0.,1.,0.))
        args.update(ring_center=(1.,0.,0.),coefficients=(16843009.,0.,16843009.,0.))
        result=normalized_terrain_channels(**args)
        self.assertEqual(result['weights_uint32'],((1<<32)-16843009,16843009,16843009))
        self.assertEqual(result['channel_words'],(1,0xffffffff,1,0xffffffff))

    def test_center_projection_preserves_its_native_addition_order(self):
        args=dict(center_offset=(1e16,0.,0.),center_depth=1e16,normal=(-1.,0.,0.),
                  ring_center=(1.,0.,0.),origin_xz=(0.,0.),coefficients=(0.,0.,1.,0.),
                  vertex_rgba=((0,0,0,0),(255,255,255,255),(0,0,0,0)))
        result=normalized_terrain_channels(**args)
        self.assertEqual(result['center_projected_xz'],(0.,0.))
        self.assertEqual(result['weights_uint32'][1],0)

    def inputs(self):
        keys=('730','7d8','7f8','818','820','828','830','880','888','890','8e0','8e8','8f0','940','948','950')
        runtime=dict.fromkeys(keys,0.);runtime['7d8']=.25
        return dict(channels=(0.,0.,0.,1.),terrain=dict.fromkeys(('10','14','18','1c','20','28'),1.),
                    runtime=runtime,contact_temperature=300.,degradation_coordinate=.5,
                    degradation_multiplier=.5,degradation_table=(1.,.6,.2),
                    surface_table=((.8,.4,2.),(.2,.1,3.)),surface_index=0)

    def test_dry_degradation_and_temperature_feed_existing_mixer(self):
        result=contact_friction_inputs(**self.inputs())
        self.assertEqual(result['area_weight'],1.)
        self.assertEqual(result['degradation'],.8)
        self.assertEqual(result['mix_inputs']['prepared_B'],.4)
        self.assertEqual(result['static_adhesion_scale'],.4)
        self.assertEqual(result['surface_factors'],(.8,.4,2.))
        self.assertAlmostEqual(result['mixed_temperature'],312.5374984741211)
        curve=(0.,-1.,1.,0.,0.,1.,1.,0.,0.)
        mixed=mix_coefficients(log_coordinate=0.,mixed_temperature=result['mixed_temperature'],
            curve838=curve,curve898=curve,curve8f8=curve,curve958=curve,pressure=1.,
            surface_static=result['surface_factors'][0],surface_kinetic=result['surface_factors'][1],
            **result['mix_inputs'])
        self.assertAlmostEqual(mixed['mu_static'],1.04)
        self.assertAlmostEqual(mixed['mu_kinetic'],.72)

    def test_saturation_removes_groove_and_marble_area_contributions(self):
        args=self.inputs();args['channels']=(1.,1.,1.,0.)
        args['runtime'].update({'730':-5.,'820':100.,'828':100.,'7f8':.5})
        result=contact_friction_inputs(**args)
        self.assertEqual(result['water'],1.)
        self.assertEqual(result['groove'],0.)
        self.assertEqual(result['area_weight'],1.)
        self.assertEqual(result['mix_inputs']['local_1748'],1.)
        # Constants are native binary approximations: do not force wet to one.
        self.assertAlmostEqual(result['wet'],1.,places=7)
        self.assertAlmostEqual(result['mix_inputs']['prepared_B'],.2,places=7)
        self.assertAlmostEqual(result['surface_factors'][0],.2,places=7)

    def test_nonzero_surface_does_not_blend_and_float_fields_round(self):
        args=self.inputs();args['channels']=(0.,0.,.5,0.);args['surface_index']=1
        args['terrain']['28']=1.+1e-9
        result=contact_friction_inputs(**args)
        self.assertEqual(result['surface_factors'],(.2,.1,3.))
        self.assertEqual(result['mix_inputs']['prepared_B'],.4)

    def test_missing_adjacent_degradation_entry_rejected(self):
        args=self.inputs();args['degradation_coordinate']=2.
        with self.assertRaisesRegex(ValueError,'adjacent'):contact_friction_inputs(**args)


if __name__=='__main__':unittest.main()
