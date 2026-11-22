import struct
import unittest
from tyres.tools.rf2_runtime_contact_snapshot import read_runtime_contacts, read_runtime_sector_thermal


class SnapshotTests(unittest.TestCase):
    def fixture(self):
        runtime=0x10000; pool=0x20000; vector=0x50000; materials=0x60000
        memory=bytearray(0x90000)
        def put(address,fmt,*values): struct.pack_into(fmt,memory,address,*values)
        put(runtime+0x700,'<I',504);put(runtime+0x708,'<Q',pool)
        put(runtime+0xd68,'<I',1);put(runtime+0xd70,'<Q',vector)
        put(runtime+0x1248,'<Q',materials);put(vector,'<Q',pool+3*0x108)
        put(runtime+0x1020,'<52f',*range(52))
        put(runtime+0xea0,'<9d',1,0,0,0,1,0,0,0,1)
        contact=pool+3*0x108
        put(contact+0x60,'<hHHBB',0,5,71,6,9)
        put(contact+0x30,'<d',.003)
        put(contact+0xc8,'<3d',0,1,0)
        put(materials+7*0x1cf8+0x68,'<d',.004)
        reads=[]
        def read(address,size,label):
            reads.append((address,size,label))
            return bytes(memory[address:address+size])
        return runtime,pool,vector,contact,put,read,reads

    def test_reads_only_validated_contact_records(self):
        runtime,pool,vector,contact,put,read,reads=self.fixture()
        result=read_runtime_contacts(read,runtime)
        self.assertEqual(result['axis_a'],(1.,0.,0.))
        self.assertEqual(result['contacts'][0]['pool_index'],3)
        self.assertEqual(result['contacts'][0]['geometry_cell'],71)
        self.assertEqual(result['contacts'][0]['material_thickness_68'],.004)
        self.assertEqual(len(result['material_coefficients']),7)
        self.assertLess(sum(n for _,n,_ in reads),2600)

    def test_bounded_friction_offsets_and_finite_guard(self):
        runtime,pool,vector,contact,put,read,reads=self.fixture()
        put(runtime+0x800,'<3d',288.15,-8.86,101.5)
        put(runtime+0xf20,'<3d',1,2,3)
        put(runtime+0xf70,'<3d',4,5,6)
        put(runtime+0x838,'<9d',*range(9))
        put(0x60000+0x1cf8+0x1b8,'<4d',1,2,3,4)
        result=read_runtime_contacts(read,runtime)
        self.assertEqual(result['friction_inputs']['wlf']['0x800'],288.15)
        self.assertEqual(result['friction_inputs']['curves']['0x838'],tuple(range(9)))
        self.assertEqual(result['material_coefficients'][0]['0x1d0'],4)
        self.assertEqual(result['normal_load_inputs']['angular_momentum'],(1,2,3))
        self.assertEqual(result['normal_load_inputs']['cached_inertia'],(4,5,6))
        put(runtime+0x810,'<d',float('nan'))
        with self.assertRaises(ValueError):read_runtime_contacts(read,runtime)

    def test_patch_tables_are_opt_in_and_exactly_bounded(self):
        runtime,pool,vector,contact,put,read,reads=self.fixture()
        put(0x60000+0x1cf8+0x228,'<f',123.5)
        result=read_runtime_contacts(read,runtime)
        self.assertNotIn('patch_lookup',result)
        self.assertFalse(any(label=='bounded material patch table' for _,_,label in reads))
        result=read_runtime_contacts(read,runtime,include_patch_tables=True)
        patch=result['patch_lookup']
        self.assertEqual(patch['material_tables'][0][0],123.5)
        self.assertEqual([len(row) for row in patch['material_tables']],[1716]*7)
        self.assertEqual(sum(n for _,n,label in reads if label=='bounded material patch table'),48048)

    def test_thermal_named_fields_and_sector_bounds(self):
        runtime,pool,vector,contact,put,read,reads=self.fixture()
        put(runtime+0x13d0,'<2B',1,0);put(runtime+0x3f8,'<I',40960)
        put(contact,'<5d',300,301,302,303,304)
        for i in range(8):put(runtime+0x400+i*0x60,'<10H',*((i*9+j)%72 for j in range(10)))
        result=read_runtime_contacts(read,runtime,include_thermal=True)
        self.assertEqual(result['contacts'][0]['thermal_state']['temperatures'],(300,301,302,303,304))
        self.assertTrue(result['thermal_inputs']['thermal_enabled'])
        self.assertFalse(result['thermal_inputs']['wear_enabled'])
        self.assertEqual(result['thermal_inputs']['sector_cells'][7],tuple(range(63,72))+(0,))
        self.assertEqual(len(result['thermal_inputs']['materials']),7)
        put(runtime+0x400,'<H',72)
        with self.assertRaisesRegex(ValueError,'sector angular'):read_runtime_contacts(read,runtime,include_thermal=True)

    def test_friction_cache_pointer_membership_and_surface_type(self):
        runtime,pool,vector,contact,put,read,reads=self.fixture()
        put(runtime+0xdd0,'<2H',4,1);put(runtime+0xdd8,'<2Q',0x80000,0x80008)
        put(0x80000,'<4H',0,1,2,3)
        put(0x80008,'<2Q',0x85000,0x81000)
        put(0x80008+0x18,'<3Q',0x82000,0x82004,0x82008)
        put(0x82000,'<12B',*range(12));put(0x81000+0x58,'<i',6)
        put(contact+0x62,'<H',0);put(contact+0xe8,'<Q',0x85000)
        put(contact+0x98,'<4d',1,2,3,4)
        result=read_runtime_contacts(read,runtime,include_friction_cache=True)
        record=result['friction_cache']['records'][0]
        self.assertEqual(record['vertex_rgba'],((0,1,2,3),(4,5,6,7),(8,9,10,11)))
        self.assertEqual(record['surface_index_58'],6)
        self.assertEqual(result['contacts'][0]['cache_index_62'],0)
        self.assertEqual(result['contacts'][0]['history_velocity'],((1,3),(2,4)))
        put(0x81000+0x58,'<i',-1)
        with self.assertRaisesRegex(ValueError,'surface index'):read_runtime_contacts(read,runtime,include_friction_cache=True)
        put(0x81000+0x58,'<i',6);put(contact+0xe8,'<Q',0x85008)
        unresolved=read_runtime_contacts(read,runtime,include_friction_cache=True)['friction_cache']['contact_associations'][0]
        self.assertIsNone(unresolved['resolved_cache_index'])
        self.assertEqual(unresolved['status'],'unresolved_native_cache_initialization_required')
        put(contact+0xe8,'<Q',0x85000);put(contact+0x62,'<H',3)
        resolved=read_runtime_contacts(read,runtime,include_friction_cache=True)['friction_cache']['contact_associations'][0]
        self.assertEqual((resolved['stored_cache_index'],resolved['resolved_cache_index']),(3,0))
        self.assertEqual(resolved['status'],'native_active_search_retarget')

    def test_bad_pool_pointer_rejected_before_record_read(self):
        runtime,pool,vector,contact,put,read,reads=self.fixture()
        put(vector,'<Q',pool+504*0x108)
        with self.assertRaises(ValueError): read_runtime_contacts(read,runtime)
        self.assertFalse(any(label=='active contact record' for _,_,label in reads))

    def test_sector_grid_allocation_membership_and_finite_guard(self):
        runtime,pool,vector,contact,put,read,reads=self.fixture()
        left,right,grid=0x50000,0x52000,0x80000
        put(runtime+0xd80,'<2Q',left,right);put(runtime+0xd98,'<Q',grid)
        pointers=tuple(left+c*0x60 if m==0 else right+c*0x60 if m==8
                       else pool+(c*7+m-1)*0x108 for c in range(72) for m in range(9))
        put(grid,'<648Q',*pointers)
        put(runtime+0x1270,'<3Q',0x84000,0x84020,0x84020)
        put(runtime+0x1298,'<3Q',0x84100,0x84110,0x84110)
        put(0x84000,'<4d',273.15,.01,373.15,0.)
        put(0x84100,'<2d',1000.,1100.)
        put(runtime+0x11a8,'<I',7);put(runtime+0x11b0,'<Q',0x86000)
        for offset in (0x1130,0x1158,0x1180):
            put(runtime+offset,'<3Q4f',0x84000,0x84020,0x84020,1.,0.,1.,1.)
        put(right+71*0x60,'<d',319.25)
        result=read_runtime_sector_thermal(read,runtime)
        self.assertEqual(len(result['states']),648)
        self.assertEqual(result['states'][-1]['temperatures'][0],319.25)
        self.assertEqual(len(result['materials']),9)
        self.assertEqual(result['gas_cp_axis'],((273.15,.01),(373.15,0.)))
        self.assertEqual(result['gas_cp_values'],(1000.,1100.))
        self.assertLess(sum(n for _,n,_ in reads),95000)
        put(grid+8,'<Q',pool+0x108)
        reads.clear()
        with self.assertRaisesRegex(ValueError,'exact angular/material'):
            read_runtime_sector_thermal(read,runtime)
        self.assertFalse(any(label=='bounded sector depth state' for _,_,label in reads))
        put(grid,'<648Q',*pointers)
        put(left,'<d',float('nan'))
        with self.assertRaisesRegex(ValueError,'Nonfinite'):
            read_runtime_sector_thermal(read,runtime)

    def test_bad_active_index_and_pool_size_rejected(self):
        runtime,pool,vector,contact,put,read,reads=self.fixture()
        put(contact+0x60,'<h',-1)
        with self.assertRaises(ValueError): read_runtime_contacts(read,runtime)
        put(runtime+0x700,'<I',503)
        with self.assertRaises(ValueError): read_runtime_contacts(read,runtime)


if __name__=='__main__': unittest.main()
