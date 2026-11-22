import unittest
from tyres.reconstruction.runtime_first_bristle import replay_first_bristle
from tyres.reconstruction.runtime_bristle_dispatch import BristleState


class FirstBristleTests(unittest.TestCase):
    def inputs(self):
        geometry=dict(axis_a=(1,0,0),axis_b=(0,1,0),axis_c=(0,0,1),ring_center=(0,2,0),normal=(0,1,0),plane_constant=0,
            geometry_pairs=((-1,0),(-.5,.5),(1,0)),profile_float4=(.25,4,0,0),material_thickness_68=.1,remaining_thickness_30=.1)
        runtime={key:0. for key in ('730','7d8','7f8','818','820','828','830','880','888','890','8e0','8e8','8f0','940','948','950')}
        material={'50':1.,'1f0':100.,'200':100.,'1f8':.01,'208':.01,'210':1.,'218':1.,'1b8':0.,'1c0':0.,'1c8':0.,'1d0':0.}
        curve=(0.,-1000.,1.,0.,0.,1000.,1.,0.,0.)
        return dict(state=BristleState(1,(.25,0,0),(0,0),0.),packed_states=1,dt=.001,geometry_inputs=geometry,
            patch_inputs=dict(runtime={'11d0':1.,'11b8':0.,'11c0':1.,'11c8':1.},table=((100.,)+(0.,)*10)*156,
                              weights=[{'index':1+2*i,'weight':0.} for i in range(5)]),
            velocity_inputs=dict(angular_velocity=(0,0,0),linear_velocity=(.1,0,0),runtime_1260=0.,material_220=1.),
            cache=dict(origin_xz=(0,0),barycentric_coefficients=(0,0,0,0),vertex_rgba=((0,0,0,100),)*3,
                       terrain_fields={key:1. for key in ('10','14','18','1c','20','28')},surface_index_58=0),
            runtime_friction=runtime,contact_temperature=300.,degradation_coordinate=0.,wear_grip=1.,degradation_table=(1.,)*32,
            surface_table=((1.,1.,1.),)*7,material=material,curves={key:curve for key in ('838','898','8f8','958')},
            wlf_inputs=dict(temperature_mix=0.,reference_temperature=300.,shift_numerator=0.,shift_denominator=1.),
            pressure_runtime={'7c8':.01,'7cc':1.,'7d0':1e30},pressure_coefficients=((0.,0.,0.,1.),)*7,
            static_rate=1.,kinetic_rate=1.,rsqrtss=lambda x: self.fail('Sticking branch must not invoke RSQRT'))

    def test_complete_sticking_chain(self):
        result=replay_first_bristle(**self.inputs())
        self.assertEqual(result['status'],'stick')
        self.assertEqual(result['dispatch'].world_force,(-.1,50.,0.))
        self.assertEqual(result['stages']['normal']['normal_load'],50)
        self.assertEqual(result['dispatch'].state.code,1)

    def test_explicit_timestep_and_outer_gate(self):
        args=self.inputs();args['dt']=0
        with self.assertRaises(ValueError):replay_first_bristle(**args)
        args=self.inputs();args['state']=BristleState(0,(0,0,0),(0,0),0.)
        args['packed_states']=0
        args['geometry_inputs']['ring_center']=(0,10,0)
        self.assertEqual(replay_first_bristle(**args)['status'],'whole_contact_gate_rejected')
        args['packed_states']=4
        self.assertEqual(replay_first_bristle(**args)['status'],'negative_new_load_outer_contact_management_required')


if __name__=='__main__':unittest.main()
