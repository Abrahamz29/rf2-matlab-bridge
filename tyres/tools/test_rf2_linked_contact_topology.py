from pathlib import Path
import struct
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from rf2_linked_contact_topology import decode_topology


class ContactTopologyTests(unittest.TestCase):
    def fixture(self,indices=()):
        r=0x10000;pool=0x20000;vector=0x50000;rows=[];raw=bytearray()
        def add(a,data):rows.append(dict(address=hex(a),size=len(data),offset=len(raw)));raw.extend(data)
        for off,fmt,val in ((0x700,'<I',504),(0x708,'<Q',pool),(0xd68,'<I',len(indices)),(0xd70,'<Q',vector)):
            add(r+off,struct.pack(fmt,val))
        if indices:add(vector,struct.pack('<'+str(len(indices))+'Q',*(pool+i*0x108 for i in indices)))
        for i,index in enumerate(indices):
            data=bytearray(0x108);struct.pack_into('<h',data,0x60,i);data[0x67]=4;add(pool+index*0x108,data)
        return dict(kind='contact_topology',phase='contacts',edge='enter',runtime=hex(r),thread=1,
                    boundary_sequence=5,ranges=rows,total_bytes=len(raw)),raw

    def test_empty_boundary(self):
        m,b=self.fixture();self.assertEqual(decode_topology(m,b,'0x10000',1)['active_count'],0)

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
