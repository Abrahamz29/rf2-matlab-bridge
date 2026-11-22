import unittest
from tyres.reconstruction.runtime_contact_load import patch_weights,patch_half_load,normal_contact_load,source_normal_damping


class ContactLoadTests(unittest.TestCase):
    def test_source_damping_retains_center_write(self):
        result=source_normal_damping(material_areas=(1,2,3,4,5,6,7),damper_middle=2,damper_per_area=False,
            vertical_damping_multipliers=(1,2,3,4,5,6,7),hysteretic_vertical_damper_per_unit_area=3)
        self.assertEqual([r['material_220'] for r in result['materials']],[1,2,3,4,5,6,7])
        self.assertEqual(result['runtime_1260'],6)

    def test_weights_signed_branch_caps_and_zero(self):
        runtime={key:1. for key in ('11e0','11e8','11f8','1200','1210','1218','1220','1228','1230','1238')}
        runtime.update({'11d8':10.,'11f0':300.,'1208':4.,'12e8':-2.,'12f0':3.})
        result=patch_weights(absolute_pressure=101330.,carcass_temperature=300.,angular_velocity=(0,0,2),runtime=runtime)
        self.assertEqual([r['index'] for r in result['weights']],[1,4,6,7,10])
        self.assertEqual([r['weight'] for r in result['weights']],[-5,0,0,-2,1])

    def test_patch_bilinear_full_width_and_extrapolation(self):
        table=[]
        for j in range(12):
            for i in range(13):table.extend((i+10*j,)+(0.,)*10)
        weights=[{'index':1+2*i,'weight':0.} for i in range(5)]
        runtime={'11d0':1.,'11b8':-1.,'11c0':2.,'11c8':1.}
        result=patch_half_load(depth=1.5,state_code=1,tangent1=(1,0,0),angular_direction=(.5,0,0),runtime=runtime,table=table,weights=weights)
        self.assertEqual(result['half_load'],(6.5+15)*.5)
        edge=patch_half_load(depth=40,state_code=1,tangent1=(1,0,0),angular_direction=(100,0,0),runtime=runtime,table=table,weights=weights)
        self.assertEqual((edge['lateral_index'],edge['depth_index'],edge['fraction'],edge['depth_fraction']),(11,10,2,20))
        self.assertEqual(patch_half_load(depth=0,state_code=0,tangent1=(),angular_direction=(),runtime={},table=(),weights=())['branch'],'new_nonpenetrating')

    def test_projected_velocity_damping_and_state_admission(self):
        args=dict(projected_point=(1,0,0),ring_center=(0,0,0),angular_velocity=(0,0,2),linear_velocity=(3,0,0),
                  tangent0=(1,0,0),normal=(0,1,0),tangent1=(0,0,1),patch_half_load=5,runtime_1260=2,material_220=2,state_code=0)
        result=normal_contact_load(**args)
        self.assertEqual(result['world_velocity'],(3,2,0))
        self.assertEqual((result['damping_force'],result['normal_load']),(8,-3))
        self.assertFalse(result['enter_dispatch'])
        self.assertEqual(result['diagnostic_12e0'],0)
        args['state_code']=1
        self.assertTrue(normal_contact_load(**args)['enter_dispatch'])


if __name__=='__main__':unittest.main()
