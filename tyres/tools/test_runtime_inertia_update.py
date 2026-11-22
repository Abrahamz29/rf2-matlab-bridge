import unittest
from tyres.reconstruction.runtime_inertia_update import force_phase_angular_velocity


class InertiaUpdateTests(unittest.TestCase):
    def inputs(self):
        lookup=[0.]*52;lookup[5:8]=[3.,5.,9.]
        return dict(runtime52=lookup,old_material_inertia=(1.,1.,1.),
                    axis_a=(1.,0.,0.),axis_b=(0.,1.,0.),axis_c=(0.,0.,1.),
                    angular_momentum=(6.,8.,16.))

    def test_identity_subtracts_old_material_inertia(self):
        r=force_phase_angular_velocity(**self.inputs())
        self.assertEqual(r['principal_inertia'],(2.,4.,8.))
        self.assertEqual(r['angular_velocity'],(3.,2.,2.))

    def test_rotated_frame_swaps_world_principal_axes(self):
        inputs=self.inputs();inputs.update(axis_a=(0.,1.,0.),axis_b=(-1.,0.,0.))
        r=force_phase_angular_velocity(**inputs)
        self.assertEqual(r['angular_velocity'],(1.5,4.,2.))
        self.assertEqual(r['inverse_world_inertia'],((.25,0.,0.),(0.,.5,0.),(0.,0.,.125)))

    def test_coupled_orientation_preserves_momentum_relation(self):
        inputs=self.inputs();inputs.update(axis_a=(.6,.8,0.),axis_b=(-.8,.6,0.))
        r=force_phase_angular_velocity(**inputs)
        # Independently rotate diagonal body inertia into world coordinates.
        # Expected inverse is [[.34,.12,0],[.12,.41,0],[0,0,.125]].
        for value,expected in zip(r['angular_velocity'],(3.,4.,2.)):
            self.assertAlmostEqual(value,expected,places=14)

    def test_rejects_zero_inertia_and_incomplete_inputs(self):
        inputs=self.inputs();inputs['old_material_inertia']=(3.,1.,1.)
        with self.assertRaisesRegex(ValueError,'nonzero'):force_phase_angular_velocity(**inputs)
        inputs=self.inputs();inputs['runtime52']=[]
        with self.assertRaisesRegex(ValueError,'52'):force_phase_angular_velocity(**inputs)


if __name__=='__main__':unittest.main()
