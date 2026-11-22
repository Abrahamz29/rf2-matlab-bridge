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
            dt=.001,geometry_inputs=geometry,thermal_state=DepthState((300.,)*5,.1,10.,(0.,)*4),remaining_time_28=1.,wear_grip=1.,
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


if __name__=='__main__':unittest.main()
