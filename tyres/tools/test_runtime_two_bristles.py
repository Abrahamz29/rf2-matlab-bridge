import unittest
from tyres.tools import test_runtime_first_bristle as fixture
from tyres.reconstruction.runtime_bristle_dispatch import BristleState
from tyres.reconstruction.runtime_heat_wear import DepthState
from tyres.reconstruction.runtime_two_bristles import replay_two_bristles


class TwoBristleTests(unittest.TestCase):
    def inputs(self):
        base=fixture.FirstBristleTests().inputs()
        for key in ('state','packed_states','contact_temperature','dt','geometry_inputs','wear_grip'):base.pop(key)
        base['rsqrtss']=lambda value:10.  # Explicit deterministic test primitive, not native-parity evidence.
        geometry=fixture.FirstBristleTests().inputs()['geometry_inputs']
        return dict(states=(BristleState(2,(.25,0,0),(.1,0),0.),BristleState(2,(.25,0,2),(.1,0),0.)),packed_states=10,
            active_index=0,dt=.001,geometry_inputs=geometry,thermal_state=DepthState((300.,)*5,.1,10.,(0.,)*4),remaining_time_28=1.,wear_grip=1.,
            thermal_enabled=True,wear_enabled=False,thermal_material={key:0. for key in ('110','118','178','1a0','1a8','1b0','158','150')}|{'100':1.,'50':1.},
            thermal_runtime={'7e0':0.,'7e8':0.,'7f0':0.},
            post_thermal_inputs=dict(abrasion_origin_a48=0.,abrasion_scale_a50=1.,abrasion_table=(0.,)*32,wear_grip_table=(1.,)*32),
            bristle_inputs=base,sector_prephase_applied=True)

    def test_j1_uses_j0_surface_heat_and_same_geometry(self):
        result=replay_two_bristles(**self.inputs())
        self.assertEqual(result['status'],'two_bristles_complete')
        first,second=result['bristles']
        self.assertGreater(first['post_thermal'].state.temperatures[4],300)
        self.assertEqual(second['replay']['stages']['log_speed'].mixed_temperature,first['post_thermal'].state.temperatures[4])
        self.assertIs(first['replay']['stages']['geometry'],second['replay']['stages']['geometry'])
        self.assertEqual(result['remaining_time_28'],(1.-.0005)-.0005)

    def test_removal_uses_prior_contact_j1_scratch_not_current_packed_j1(self):
        args=self.inputs();args['states']=(BristleState(1,(0,0,0),(0,0),0.),BristleState(0,(0,0,0),(0,0),0.));args['packed_states']=1
        args['bristle_inputs']['patch_inputs']['table']=((-100.,)+(0.,)*10)*156
        args['bristle_inputs']['velocity_inputs']['linear_velocity']=(0.,1.,0.)
        with self.assertRaisesRegex(ValueError,'unknown incoming j1 scratch'):replay_two_bristles(**args)
        kept=replay_two_bristles(**args,removal_prior_state1=1)
        removed=replay_two_bristles(**args,removal_prior_state1=0)
        self.assertFalse(kept['removed']);self.assertTrue(removed['removed'])
        self.assertEqual(kept['states'],removed['states'])

    def test_sector_admission_is_explicit(self):
        args=self.inputs();args['sector_prephase_applied']=False
        with self.assertRaises(ValueError):replay_two_bristles(**args)

    def test_wear_changes_state_but_not_cached_geometry(self):
        args=self.inputs();args['wear_enabled']=True
        args['thermal_material'].update({'80':0.,'88':.01,'90':0.,'180':.1,'188':.01,'190':.01,'198':.1,'68':.1,'70':10.})
        args['post_thermal_inputs']['abrasion_table']=(1e-4,)*32
        result=replay_two_bristles(**args)
        self.assertLess(result['thermal_state'].thickness_30,.1)
        self.assertTrue(all(row['post_thermal'].used_removal>0 for row in result['bristles']))
        self.assertEqual(result['bristles'][1]['replay']['stages']['geometry'].wear_depth,0)
        self.assertEqual(result['thermal_state'].reciprocal_38,1/(result['thermal_state'].thickness_30+1.1754943508222875e-38))

    def test_negative_new_bristle_continues_second_without_heat(self):
        args=self.inputs();args['states']=(BristleState(0,(7,8,9),(4,5),0.),BristleState(1,(.25,0,0),(0,0),0.));args['packed_states']=4
        args['geometry_inputs']['geometry_pairs']=((1,0),(-1,0),(1,0))
        result=replay_two_bristles(**args)
        self.assertEqual(result['status'],'two_bristles_complete')
        self.assertEqual(result['states'][0],args['states'][0])
        self.assertEqual(result['bristles'][0]['replay']['status'],'negative_new_load_noop')
        self.assertIsNone(result['bristles'][0]['post_thermal'])
        self.assertEqual(result['bristles'][1]['replay']['status'],'stick')
        self.assertEqual(result['remaining_time_28'],1.-.0005)

    def test_whole_contact_noop_preserves_all_state(self):
        args=self.inputs();args['states']=(BristleState(0,(7,8,9),(4,5),0.),)*2;args['packed_states']=0
        args['geometry_inputs']['ring_center']=(0,10,0)
        result=replay_two_bristles(**args)
        self.assertEqual(result['states'],args['states'])
        self.assertEqual(result['thermal_state'],args['thermal_state'])
        self.assertEqual(result['remaining_time_28'],1)
        self.assertEqual(result['diagnostics'],dict(normal_power_13d8=0.,damping_power_13e0=0.,sliding_power_13e8=0.,abrasion_rate_13f0=0.))


if __name__=='__main__':unittest.main()
