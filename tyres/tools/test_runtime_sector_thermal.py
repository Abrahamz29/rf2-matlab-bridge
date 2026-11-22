from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'reconstruction'))
from runtime_heat_wear import DepthState
from runtime_sector_thermal import update_sector_thermal, MATERIAL_KEYS, FIXED_INTERVAL


class SectorThermalTests(unittest.TestCase):
    def fixture(self):
        states=tuple(tuple(DepthState((300.,)*5,.01,100.,(0.,)*4) for m in range(9)) for c in range(10))
        materials=[dict.fromkeys(MATERIAL_KEYS,0.) for m in range(9)]
        args=dict(remaining_times_28=((.001,)*7,)*10,histories_f0=((0.,)*7,)*10,
                  thermal_enabled=True,wear_enabled=False,sector_heat_58=0.,
                  gas_temperature=300.,gas_factor=1.,angular_speed=10.,radius_718=.3,
                  emissivity_1250=0.,history_origin_b58=290.,history_rate_b60=.1)
        return states,materials,args

    def test_disabled_clears_heat_and_computes_old_weighted_temperature(self):
        states,m,a=self.fixture()
        for mat in m:mat['98']=1.
        a.update(thermal_enabled=False,wear_enabled=True,sector_heat_58=144.)
        r=update_sector_thermal(states,m,**a)
        self.assertEqual(r.states,states)
        self.assertEqual(r.weighted_temperature_50,9*9*300.)
        self.assertEqual(r.sector_heat_58,0.)
        self.assertEqual(r.histories_f0,a['histories_f0'])

    def test_rim_heat_precedes_snapshot_and_depth(self):
        states,m,a=self.fixture();m[0]['108']=2.;a['sector_heat_58']=144.
        r=update_sector_thermal(states,m,**a)
        self.assertEqual(r.states[0][0].temperatures,(302.,300.,300.,300.,300.))
        self.assertEqual(r.states[9][0],states[9][0])
        self.assertEqual(r.remaining_times_28[0],(FIXED_INTERVAL,)*7)
        self.assertEqual(r.remaining_times_28[9],(.001,)*7)

    def test_boundary_receives_circumferential_heat_only(self):
        states,m,a=self.fixture();states=[list(row) for row in states]
        states[9][4]=DepthState((400.,)*5,.01,100.,(0.,)*4)
        m[4]['160']=2.;a['dt']=.01
        r=update_sector_thermal(states,m,**a)
        self.assertEqual(r.states[8][4].temperatures[0],302.)
        self.assertEqual(r.states[9][4].temperatures,(398.,400.,400.,400.,400.))
        self.assertEqual(r.states[7][4].temperatures[0],300.)

    def test_crosswidth_uses_old_snapshot(self):
        states,m,a=self.fixture();states=[list(row) for row in states]
        states[0][1]=DepthState((400.,)*5,.01,100.,(0.,)*4)
        for mat in m:mat['168']=mat['170']=1.
        a['dt']=.1;r=update_sector_thermal(states,m,**a)
        self.assertEqual(tuple(r.states[0][i].temperatures[0] for i in range(3)),(310.,380.,310.))

    def test_history_uses_updated_depth_two_and_caps(self):
        states,m,a=self.fixture();states=[list(row) for row in states]
        states[0][1]=DepthState((300.,900.,320.,300.,300.),.01,100.,(0.,)*4)
        a['wear_enabled']=True;r=update_sector_thermal(states,m,**a)
        self.assertEqual(r.histories_f0[0][0],3.)
        a['history_rate_b60']=100.;r=update_sector_thermal(states,m,**a)
        self.assertEqual(r.histories_f0[0][0],30.999999)

    def test_first_sidewall_gas_coefficient_not_zero(self):
        states,m,a=self.fixture();m[0].update({'120':2.,'28':3.,'0':4.,'f8':1.})
        a.update(gas_temperature=310.,dt=.01)
        r=update_sector_thermal(states,m,**a)
        self.assertEqual(r.convection_coefficients[0][0],.24)
        self.assertEqual(r.states[0][0].temperatures[0],302.4)
        expected=310.
        for _ in range(9):expected-=2.4
        self.assertEqual(r.gas_temperature_12c0,expected)

    def test_radiation_uses_old_surface_temperature(self):
        states,m,a=self.fixture();m[1].update({'48':2.,'20':3.,'100':4.,'138':5.})
        a.update(emissivity_1250=.8,dt=.01)
        r=update_sector_thermal(states,m,**a)
        coeff=((2.*3.)*((.01*5.67037321e-08)*.8))*4.
        conv=((298.15-300.)*(5.*((2.*3.)*.01)))*4.+300.
        self.assertEqual(r.states[0][1].temperatures[4],(7902040563.763504-(300.*300.)**2)*coeff+conv)


if __name__=='__main__':unittest.main()
