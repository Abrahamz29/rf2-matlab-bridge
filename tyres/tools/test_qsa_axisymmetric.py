import math
import unittest
from dataclasses import replace
from tyres.tools import test_qsa_force_assembly as fixtures
from tyres.reconstruction.qsa_axisymmetric import assemble_axisymmetric,axisymmetric_step
from tyres.reconstruction.qsa_initialization import build_mesh
from tyres.reconstruction.qsa_step import StepState,GasSettings

class AxisymmetricTests(unittest.TestCase):
    def fixture(self):
        kw=fixtures.AssemblyTests().fixture();p=kw['positions']; links=[]
        mesh=build_mesh(kw['inner_geometry'],kw['outer_geometry'],section_count=4,layer_count=2)
        for a in range(2):
            row=[]
            for b in mesh[a].neighbors:
                if b is None:row.append(None);continue
                d=[p[b][c]-p[a][c] for c in range(3)]
                row.append(dict(rest_length=math.sqrt(d[1]*d[1]+d[0]*d[0]+d[2]*d[2]),tension_stiffness=0.,compression_stiffness=0.,damping=0.))
            links.append(tuple(row))
        kw.update(link_coefficients=links,existing_forces=((17.,18.,19.),)*len(p),existing_plane_magnitudes=(7.,)*len(p))
        return kw

    def test_native_schedule_carried_inactive_slots_and_unscaled_contact(self):
        kw=self.fixture();r=assemble_axisymmetric(**kw)
        self.assertEqual(tuple(r.stages),('initial','bulk_sector_0','bulk_sector_3','inner_links','pressure_sector_3','pressure_sector_0','anchors','outer_plane'))
        for f in r.forces[:4]:
            for x in f:self.assertAlmostEqual(x,0.,places=11)
        self.assertEqual(r.forces[8:12],kw['existing_forces'][8:12])
        self.assertEqual(r.plane_magnitudes,(7.,7.,0.,0.)+(7.,)*12)

    def test_sector_normalization_and_global_load_divided_by_sections(self):
        kw=self.fixture();kw.update(selected_force=(16.,8.,4.));r=assemble_axisymmetric(**kw)
        self.assertEqual(r.reciprocals[7],.5)
        self.assertEqual(tuple(sum(row[c] for row in r.stages['initial'][:4]) for c in range(3)),(4.,2.,1.))

    def test_seven_link_slots_both_endpoints(self):
        kw=self.fixture(); links=[list(row) for row in kw['link_coefficients']]
        links[1][6]=None # excluded slot is not required
        links[0][0]={**links[0][0],'rest_length':.5,'tension_stiffness':2.}
        kw['link_coefficients']=links;r=assemble_axisymmetric(**kw)
        before=r.stages['bulk_sector_3'];after=r.stages['inner_links']
        for c in range(3):self.assertAlmostEqual(after[0][c]-before[0][c],-(after[4][c]-before[4][c]))
        self.assertNotEqual(after[0],before[0])

    def test_step_active_history_neighbors_and_all_node_damping(self):
        kw=self.fixture();p=kw.pop('positions');v=list(kw.pop('velocities'));v[8]=(2.,0.,0.)
        m=kw.pop('masses');groups=kw.pop('bulk_groups');f=kw.pop('existing_forces');contact=kw.pop('existing_plane_magnitudes')
        offset=kw.pop('plane_offset');width=kw.pop('width_parameter');kw.pop('inner_pressure')
        s=StepState(p,tuple(v),f,m,groups,0.,0xffffffff,1.,offset,(0.,0.),width)
        r=axisymmetric_step(s,assembly_inputs=kw,gas=GasSettings(True,0.,0.,0.,0.),step_factor=1.,time_scale=.01,previous_plane_magnitudes=contact,auto_damping=True)
        self.assertEqual(r.previous_forces,f[:4]);self.assertEqual(r.state.step_counter,0);self.assertTrue(r.refresh_rotations)
        self.assertEqual(r.state.damping,.99);self.assertEqual(r.state.positions[8:12],p[8:12])
        self.assertEqual(r.state.velocities[8],(2.,0.,0.));self.assertEqual(r.measured_contact_load,98.)
        for i in range(4):self.assertAlmostEqual(r.state.positions[i][0],r.state.positions[i+4][0])

if __name__=='__main__':unittest.main()
