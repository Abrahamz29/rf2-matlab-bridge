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
        self.assertLess(sum(n for _,n,_ in reads),2000)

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
