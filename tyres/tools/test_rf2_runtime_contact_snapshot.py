import struct
import unittest
from tyres.tools.rf2_runtime_contact_snapshot import read_runtime_contacts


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

    def test_bad_pool_pointer_rejected_before_record_read(self):
        runtime,pool,vector,contact,put,read,reads=self.fixture()
        put(vector,'<Q',pool+504*0x108)
        with self.assertRaises(ValueError): read_runtime_contacts(read,runtime)
        self.assertFalse(any(label=='active contact record' for _,_,label in reads))

    def test_bad_active_index_and_pool_size_rejected(self):
        runtime,pool,vector,contact,put,read,reads=self.fixture()
        put(contact+0x60,'<h',-1)
        with self.assertRaises(ValueError): read_runtime_contacts(read,runtime)
        put(runtime+0x700,'<I',503)
        with self.assertRaises(ValueError): read_runtime_contacts(read,runtime)


if __name__=='__main__': unittest.main()
