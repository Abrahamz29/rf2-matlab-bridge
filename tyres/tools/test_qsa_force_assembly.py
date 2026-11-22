import math
import unittest
from tyres.reconstruction.qsa_initialization import build_mesh,bulk_cells
from tyres.reconstruction.qsa_bulk import initialize_hex
from tyres.reconstruction.qsa_force_assembly import PreparedBulkCell,group_bulk_cells,assemble_forces


class AssemblyTests(unittest.TestCase):
    def fixture(self):
        inner=((-0.2,-1.),(.2,-1.)); outer=((-0.2,-1.2),(.2,-1.2))
        nodes=build_mesh(inner,outer,section_count=4,layer_count=2)
        p=tuple(node.position for node in nodes)
        cells=[]
        for indices in bulk_cells(profile_count=2,section_count=4,layer_count=2):
            cp=tuple(p[i] for i in indices)
            cells.append(PreparedBulkCell(indices,cp,1.,initialize_hex(cp,100,.25)))
        groups=group_bulk_cells(cells,profile_count=2,layers=2,sections=4)
        links=[]
        for node in nodes[:2]:
            row=[]
            for neighbor in node.neighbors[:4]:
                if neighbor is None: row.append(None); continue
                delta=tuple(b-a for a,b in zip(node.position,p[neighbor]))
                length=math.sqrt(delta[1]**2+delta[0]**2+delta[2]**2)
                row.append(dict(rest_length=length,tension_stiffness=0.,compression_stiffness=0.,damping=0.))
            links.append(tuple(row))
        return dict(positions=p,velocities=((0.,0.,0.),)*len(p),masses=(1.,)*len(p),
                    inner_geometry=inner,outer_geometry=outer,layers=2,sections=4,bulk_groups=groups,
                    link_coefficients=links,anchor_stiffness=(10.,10.),plane_stiffness=(10.,10.),
                    plane_normal=(0.,0.,1.),plane_offset=-10.,inner_pressure=0.,outer_pressure=0.,width_parameter=2.)

    def test_complete_prepared_chain_and_stage_order(self):
        r=assemble_forces(**self.fixture())
        self.assertEqual(tuple(r.stages),('initial',*(f'bulk_color_{i}' for i in range(8)),
                                        'inner_links','boundary_pressure','anchors','outer_plane'))
        for force in r.forces:
            for value in force:self.assertAlmostEqual(value,0.,places=11)
        self.assertEqual(r.forces,r.stages['outer_plane'])

    def test_native_groups_and_complete_admission(self):
        kwargs=self.fixture(); groups=kwargs['bulk_groups']
        self.assertEqual(tuple(map(len,groups)),(2,0,0,0,2,0,0,0))
        self.assertEqual(groups[0][0].nodes[0],0)
        self.assertEqual(groups[0][1].nodes[0],8)
        self.assertEqual(groups[4][0].nodes[0],4)
        with self.assertRaises(ValueError): group_bulk_cells([],profile_count=2,layers=2,sections=4)

    def test_plane_last_and_selected_force_initial(self):
        kwargs=self.fixture();kwargs.update(plane_offset=0.,selected_force=(16.,0.,0.),outer_pressure=2.)
        r=assemble_forces(**kwargs)
        self.assertAlmostEqual(sum(row[0] for row in r.stages['initial']),16)
        for i,(before,after) in enumerate(zip(r.stages['anchors'],r.forces)):
            self.assertEqual(before[0],after[0]);self.assertEqual(before[1],after[1])
            self.assertAlmostEqual(after[2]-before[2],r.plane_magnitudes[i])
            if (i//2)%2==0:self.assertEqual(r.plane_magnitudes[i],0)

    def test_no_capture_and_missing_prepared_inputs(self):
        kwargs=self.fixture();kwargs['capture_stages']=False
        self.assertEqual(assemble_forces(**kwargs).stages,{})
        kwargs['bulk_groups']=()
        with self.assertRaises(ValueError): assemble_forces(**kwargs)


if __name__=='__main__':unittest.main()
