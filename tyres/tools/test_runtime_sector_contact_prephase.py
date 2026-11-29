import unittest
from tyres.reconstruction.runtime_sector_contact_prephase import prepare_sector_contact_states
from tyres.reconstruction.runtime_sector_thermal import MATERIAL_KEYS,FIXED_INTERVAL


class PrephaseTests(unittest.TestCase):
    def fixture(self):
        materials=[{'0x'+k:0. for k in MATERIAL_KEYS} for _ in range(9)]
        materials[1]['0x160']=2.
        states=[dict(angular_cell=c,material_index=m,temperatures=(400. if c==18 and m==1 else 300.,)*5,
                     thickness_30=.01,reciprocal_38=100.,coefficients_40_58=(0.,)*4,remaining_time_28=.001,degradation_coordinate_f0=0.)
                for c in range(72) for m in range(9)]
        return dict(thermal_inputs=dict(sector_phase=65535,thermal_enabled=True,wear_enabled=True),spring_inputs=dict(angular_velocity=(0,0,10)),
            sector_thermal_inputs=dict(states=states,materials=materials,gas_cp_axis=((250.,.01),(350.,.01)),gas_cp_values=(2.,2.),gas_cp_boundary_policy=(1.,-1e30,1.,1e30),
                runtime_fields={'0x12c0':300.,'0x1268':1.,'0x12b8':3.,'0x718':.3,'0x1250':0.,'0xb58':290.,'0xb60':.1},
                sectors=[dict(cells=[(s*9+i)%72 for i in range(10)],fields=[0.]*9) for s in range(8)]),
            contacts=[dict(pool_index=1,geometry_cell=17,material_index=0),dict(pool_index=2,geometry_cell=18,material_index=0)])

    def test_updated_selected_and_boundary_contact_inputs(self):
        r=prepare_sector_contact_states(self.fixture(),1/2400)
        a,b=r['contacts'][1],r['contacts'][2]
        self.assertTrue(a['sector_affected']);self.assertTrue(b['sector_affected'])
        self.assertEqual(a['thermal_state']['temperatures'][0],300.+(100.*FIXED_INTERVAL)*2.)
        self.assertEqual(b['thermal_state']['temperatures'][0],400.-(100.*FIXED_INTERVAL)*2.)
        self.assertEqual(a['thermal_state']['remaining_time_28'],FIXED_INTERVAL)
        self.assertEqual(b['thermal_state']['remaining_time_28'],.001)
        self.assertEqual(a['degradation_coordinate_f0'],1.)
        self.assertEqual(b['degradation_coordinate_f0'],0.)
        self.assertEqual(r['stages'][0]['gas_factor'],1/6)

    def test_multiple_sectors_freeze_cp_and_exchange_reference(self):
        fixture=self.fixture();captured=fixture['sector_thermal_inputs']
        fixture['thermal_inputs']['sector_phase']=0
        captured['gas_cp_values']=(1.,3.)
        captured['runtime_fields']['0x12c0']=310.
        for material in captured['materials']:
            material['0x160']=0.
            for key in ('0','28','120','f8'):material['0x'+key]=1.
        for row in captured['states']:row['temperatures']=(300.,)*5
        result=prepare_sector_contact_states(fixture,131072/98304000.)
        stages=result['stages'];self.assertEqual(len(stages),2)
        self.assertEqual([s['gas_reference'] for s in stages],[310.,310.])
        self.assertEqual(stages[0]['cp'],stages[1]['cp'])
        self.assertEqual(stages[0]['gas_factor'],stages[1]['gas_factor'])
        gas=310.;q=10.*FIXED_INTERVAL;factor=stages[0]['gas_factor']
        for stage in stages:
            self.assertEqual(stage['gas_before'],gas)
            for _ in range(81):gas=gas-q*factor
            self.assertEqual(stage['result'].gas_temperature_12c0,gas)
            self.assertEqual(stage['result'].states[0][0].temperatures[0],300.+q)
        self.assertLess(gas,310.)
        self.assertEqual(result['gas_temperature_precontact'],gas)

    def test_source_couplings_replace_only_constants_without_mutation(self):
        from copy import deepcopy
        from tyres.reconstruction.runtime_source_thermal import depth_coefficients
        fields={hex(i*8):1. for i in range(31)}
        produced=depth_coefficients(fields,(1.,1.,1.))
        source=dict(source_sha256='fixture-source',materials=[dict(prepared_inputs=fields,**produced) for _ in range(9)])
        fixture=self.fixture();original=deepcopy(fixture)
        result=prepare_sector_contact_states(fixture,1/2400,source_thermal=source)
        self.assertEqual(fixture,original)
        self.assertEqual(result['source_coverage']['replaced_values'],27)
        self.assertEqual(result['contacts'][1]['thermal_state']['temperatures'][0],300.+(100.*FIXED_INTERVAL)*5.)
        self.assertEqual(result['contacts'][2]['thermal_state']['temperatures'][0],400.-(100.*FIXED_INTERVAL)*5.)
        self.assertEqual(result['contacts'][2]['thermal_state']['remaining_time_28'],.001)
        self.assertEqual(result['contacts'][2]['thermal_state']['thickness_30'],.01)

    def test_no_selected_sector_preserves_contact_inputs(self):
        fixture=self.fixture();fixture['thermal_inputs']['sector_phase']=0
        r=prepare_sector_contact_states(fixture,1/2400)
        self.assertEqual(r['stages'],[])
        self.assertEqual(r['contacts'][1]['thermal_state']['remaining_time_28'],.001)
        self.assertFalse(r['contacts'][1]['sector_affected'])


if __name__=='__main__':unittest.main()
