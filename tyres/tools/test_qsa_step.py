from dataclasses import replace
import unittest
from tyres.tools import test_qsa_force_assembly as assembly_tests
from tyres.reconstruction.qsa_bulk import initialize_hex
from tyres.reconstruction.qsa_step import StepState,GasSettings,nonaxisymmetric_step
from tyres.reconstruction.qsa_air_volume import air_volume


class StepTests(unittest.TestCase):
    def fixture(self):
        values=assembly_tests.AssemblyTests().fixture()
        p=values.pop('positions');v=values.pop('velocities');m=values.pop('masses')
        cells=values.pop('bulk_groups');offset=values.pop('plane_offset');width=values.pop('width_parameter')
        values.pop('inner_pressure')
        return StepState(p,v,((0.,0.,0.),)*len(p),m,cells,0.,0,1.,offset,(0.,0.),width),values

    def test_fixed_pressure_history_before_force_and_dt(self):
        state,inputs=self.fixture()
        state=replace(state,forces=((1.,0.,0.),)*len(state.positions))
        r=nonaxisymmetric_step(state,assembly_inputs=inputs,gas=GasSettings(True,0.,0.,0.,0.),
                                step_factor=2.,time_scale=.5)
        self.assertEqual(r.previous_forces,state.forces)
        self.assertEqual(r.effective_dt,.0002)
        self.assertEqual(r.state.step_counter,1)
        self.assertFalse(r.refresh_rotations)
        self.assertIsNone(r.gas_volume)
        for old,pos,velocity in zip(state.positions,r.state.positions,r.state.velocities):
            self.assertAlmostEqual(velocity[0],-.1*.0002,places=14)
            self.assertAlmostEqual(pos[0],old[0]-.1*.0002*.0002,places=14)
        self.assertEqual(r.state.forces,r.assembly.forces)

    def test_refresh_every32_and_uint32_wrap(self):
        state,inputs=self.fixture()
        for counter,next_counter in ((30,31),(31,32),(0xffffffff,0)):
            r=nonaxisymmetric_step(replace(state,step_counter=counter),assembly_inputs=inputs,
                                    gas=GasSettings(True,0.,0.,0.,0.),step_factor=0.,time_scale=1.,capture_stages=False)
            self.assertEqual(r.state.step_counter,next_counter)
            self.assertEqual(r.refresh_rotations,next_counter%32==0)
            self.assertEqual(r.assembly.stages,{})

    def test_gas_pressure_uses_old_volume_and_native_order(self):
        state,inputs=self.fixture(); gas=GasSettings(False,-999.,.001,298.15,.01)
        # Native profile traversal gives positive signed enclosed volume.
        def reflect(points): return tuple((-x,y,z) for x,y,z in points)
        groups=tuple(tuple(replace(cell,reference_positions=reflect(cell.reference_positions),
                                  tetra_records=initialize_hex(reflect(cell.reference_positions),100,.25))
                           for cell in group) for group in state.bulk_groups)
        state=replace(state,positions=reflect(state.positions),bulk_groups=groups)
        for key in ('inner_geometry','outer_geometry'):
            inputs[key]=tuple((-x,y) for x,y in inputs[key])
        old=air_volume(state.positions,[p[0] for p in inputs['inner_geometry']],section_count=4,layer_count=2,rim_volume=.01)
        r=nonaxisymmetric_step(state,assembly_inputs=inputs,gas=gas,step_factor=1.,time_scale=.01)
        self.assertEqual(r.gas_volume,old)
        self.assertEqual(r.pressure_pa,(.001*8.31447215*298.15)/old.volume)
        new=air_volume(r.state.positions,[p[0] for p in inputs['inner_geometry']],section_count=4,layer_count=2,rim_volume=.01)
        self.assertNotEqual(new.volume,old.volume)

    def test_auto_damping_and_contact_controller_use_pre_move_state(self):
        state,inputs=self.fixture()
        state=replace(state,velocities=((3.,4.,0.),)*len(state.positions),plane_offset=0.)
        r=nonaxisymmetric_step(state,assembly_inputs=inputs,gas=GasSettings(True,0.,0.,0.,0.),
                               step_factor=1.,time_scale=.01,auto_damping=True,goal_load=100.)
        self.assertEqual(r.state.damping,.9994-5*.001)
        measured=0.
        for value in r.assembly.plane_magnitudes: measured=measured+value
        self.assertEqual(r.measured_contact_load,measured)
        self.assertEqual(r.state.plane_offset,(100.-measured)*3e-9)

    def test_missing_dynamic_admission_and_nonpositive_gas_volume(self):
        state,inputs=self.fixture()
        with self.assertRaises(ValueError):
            nonaxisymmetric_step(state,assembly_inputs={**inputs,'inner_pressure':0},gas=GasSettings(True,0,0,0,0),step_factor=1,time_scale=1)
        with self.assertRaises(ValueError):
            nonaxisymmetric_step(state,assembly_inputs=inputs,gas=GasSettings(False,0,1,300,1e9),step_factor=1,time_scale=1)


if __name__=='__main__': unittest.main()
