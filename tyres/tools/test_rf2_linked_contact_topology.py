from pathlib import Path
import struct
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from rf2_linked_contact_topology import decode_topology


class ContactTopologyTests(unittest.TestCase):
    def fixture(self,indices=(),geometry=False):
        r=0x10000;pool=0x20000;vector=0x50000;rows=[];raw=bytearray()
        def add(a,data):rows.append(dict(address=hex(a),size=len(data),offset=len(raw)));raw.extend(data)
        for off,fmt,val in ((0x700,'<I',504),(0x708,'<Q',pool),(0xd68,'<I',len(indices)),(0xd70,'<Q',vector)):
            add(r+off,struct.pack(fmt,val))
        if indices:add(vector,struct.pack('<'+str(len(indices))+'Q',*(pool+i*0x108 for i in indices)))
        for i,index in enumerate(indices):
            data=bytearray(0x108);struct.pack_into('<h',data,0x60,i);data[0x67]=4;add(pool+index*0x108,data)
        if geometry:
            add(r+0x1020,struct.pack('<52f',*([1.]*52)));add(r+0x1248,struct.pack('<Q',0x60000))
            for j in range(7):add(0x60000+(j+1)*0x1cf8+0x68,struct.pack('<d',.003))
        return dict(kind='contact_topology',phase='contacts',edge='enter',runtime=hex(r),thread=1,
                    boundary_sequence=5,ranges=rows,total_bytes=len(raw),geometry_inputs=geometry),raw

    def test_current_geometry_and_hash(self):
        m,b=self.fixture((20,),True);r=decode_topology(m,b,'0x10000',1)
        self.assertEqual(r['geometry_inputs']['runtime52'],(1.,)*52)
        self.assertEqual(r['geometry_inputs']['material_thickness_68'],(.003,)*7)
        old=r['raw_sha256'];struct.pack_into('<d',b,len(b)-8,.004)
        self.assertNotEqual(decode_topology(m,b,'0x10000',1)['raw_sha256'],old)

    def test_reject_nonfinite_current_thickness(self):
        m,b=self.fixture((),True);struct.pack_into('<d',b,len(b)-8,float('nan'))
        with self.assertRaises(ValueError):decode_topology(m,b,'0x10000',1)

    def test_geometry_only_contact_enter(self):
        m,b=self.fixture((),True);m['edge']='leave'
        with self.assertRaises(ValueError):decode_topology(m,b,'0x10000',1)

    def test_empty_boundary(self):
        m,b=self.fixture();self.assertEqual(decode_topology(m,b,'0x10000',1)['active_count'],0)

    def test_contact_leave_same_gates(self):
        m,b=self.fixture((20,3));m['edge']='leave'
        r=decode_topology(m,b,'0x10000',1)
        self.assertEqual(r['active_count'],2)
        self.assertEqual(r['edge'],'leave')

    def test_ordered_active_descriptor(self):
        m,b=self.fixture((20,3));r=decode_topology(m,b,'0x10000',1)
        self.assertEqual([x['pool_index'] for x in r['contacts']],[20,3]);self.assertEqual(r['contacts'][0]['packed_states'],4)

    def test_reject_duplicate_membership(self):
        m,b=self.fixture((3,3))
        with self.assertRaises(ValueError):decode_topology(m,b,'0x10000',1)

    def test_reject_wrong_thread(self):
        m,b=self.fixture()
        with self.assertRaises(ValueError):decode_topology(m,b,'0x10000',2)


if __name__=='__main__':unittest.main()
