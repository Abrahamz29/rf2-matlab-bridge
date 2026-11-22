from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_bristle_dispatch import BristleState,dispatch_bristle
from runtime_bristle_sliding import transition_load


class DispatchTests(unittest.TestCase):
    def test_prepared_geometry_to_activation_basis(self):
        from tyres.reconstruction.runtime_contact_geometry import prepare_contact_geometry
        geometry=prepare_contact_geometry(axis_a=(1,0,0),axis_b=(0,1,0),axis_c=(0,0,1),ring_center=(0,2,0),
            normal=(0,1,0),plane_constant=0,geometry_pairs=((-1,0),(-.5,.5),(1,0)),
            profile_float4=(.25,4,0,0),material_thickness_68=.1,remaining_thickness_30=.1)
        common=self.common();common.update(contact_point=geometry.bristle_points[0],ring_center=(0,2,0),
            tangent0=geometry.tangent0,normal=geometry.normal,tangent1=geometry.tangent1)
        result=dispatch_bristle(BristleState(0,(0,0,0),(0,0),0.),common=common,prepared_history=0,effective_load=20,
            activation_parameters=dict(normal_velocity=0,penetration=geometry.depths[0],dt=.1,static_curve_value=0,
                material_1c0=0,material_1b8=0,static_adhesion_scale=1,static_relaxation=1),transition_provider=None,rsqrtss=None)
        self.assertEqual(result.state.anchor,geometry.bristle_points[0])
        self.assertEqual(result.world_force,(0,20,0))

    def common(self):
        return dict(contact_point=(0,0,0),ring_center=(0,0,-1),tangent0=(1,0,0),normal=(0,0,1),tangent1=(0,1,0),
                    tangent_velocity=(0,0),spring=(100,100),damping=(1,1),inverse_spring=(.01,.01),
                    normal_load=20,static_coefficient=1,kinetic_coefficient=.5)

    def test_actual_multistep_state_chain(self):
        calls=[]
        def provider(**values):
            calls.append((values.pop('from_state'),values.pop('to_state')))
            return transition_load(**values,material_input=0,material_slope=0,material_intercept=0,adhesion_scale=1,relaxation=1)
        common=self.common();state=BristleState(0,(9,9,9),(0,0),0.)
        activation=dict(normal_velocity=0,penetration=0,dt=.1,static_curve_value=0,material_1c0=0,material_1b8=0,static_adhesion_scale=1,static_relaxation=1)
        def step():return dispatch_bristle(state,common=common,prepared_history=0,effective_load=20,
                           activation_parameters=activation,transition_provider=provider,rsqrtss=lambda x:1.)
        result=step();self.assertEqual(result.branch,'activation');state=result.state
        common['contact_point']=(-.1,0,0)
        result=step();self.assertEqual(result.branch,'stick');self.assertEqual(result.world_force,(10,0,20));state=result.state
        common.update(contact_point=(-1,0,0),tangent_velocity=(1,0))
        result=step();self.assertEqual(result.branch,'stick_to_slide');self.assertEqual(result.damping_power,1)
        self.assertEqual(result.sliding_power_unscaled,0);state=result.state
        result=step();self.assertEqual(result.branch,'slide');self.assertEqual(result.sliding_power_unscaled,10);state=result.state
        common['tangent_velocity']=(-1,0)
        result=step();self.assertEqual(result.branch,'slide_to_stick');self.assertEqual(result.state.code,1)
        self.assertEqual(result.state.history_velocity,(1,0));self.assertEqual(calls,[(1,2),(2,1)])

    def test_unused_providers_never_called_and_nonpositive_clears_state(self):
        def forbidden(**kwargs):raise AssertionError('Unused branch provider called')
        common=self.common();state=BristleState(1,(0,0,0),(1,0),1.)
        result=dispatch_bristle(state,common=common,prepared_history=2,effective_load=20,activation_parameters={},
                                transition_provider=forbidden,rsqrtss=forbidden)
        self.assertEqual(result.state.micro_history_float32,2)
        result=dispatch_bristle(state,common=common,prepared_history=2,effective_load=0,activation_parameters={},
                                transition_provider=forbidden,rsqrtss=forbidden)
        self.assertEqual(result.state.code,0)
        self.assertEqual(result.state.anchor,state.anchor)
        self.assertEqual(result.state.micro_history_float32,2.)
        self.assertEqual(result.world_force,(0.,0.,0.))

    def test_unknown_packed_state_explicitly_rejected(self):
        with self.assertRaises(NotImplementedError):
            dispatch_bristle(BristleState(3,(0,0,0),(0,0),0.),common={},prepared_history=0,effective_load=1,
                             activation_parameters={},transition_provider=None,rsqrtss=None)


if __name__=='__main__':unittest.main()
