import hashlib
import struct
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from rf2_accepted_leaf_schema import decode_leaves


class AcceptedLeafTests(unittest.TestCase):
    def fixture(self,n=2):
        raw=bytearray(struct.pack('<QI4x3Q',0x20000,1,0x30000,0x40000,0x50000));rows=[]
        for j in range(n):
            raw+=struct.pack('<6f2I6dH',0,0,0,1,1,1,n,0,.2,1,.2,.2,-1,.2,10+j)
            rows.append(dict(leaf='0x20000',segment=hex(0x30000+j*48),id_address=hex(0x50000+j*2),local_ordinal=j,index=j))
        meta=dict(phase='accepted_leaves',record_count=n,total_bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),rows=rows)
        return meta,raw,[dict(pool_index=10+j) for j in range(n)]

    def test_complete_and_empty(self):
        self.assertEqual(len(decode_leaves(*self.fixture())),2)
        self.assertEqual(decode_leaves(*self.fixture(0)),[])

    def test_wrong_source_pointer(self):
        for field in ('leaf','segment','id_address'):
            m,b,c=self.fixture();m['rows'][0][field]='0x60000'
            with self.assertRaises(ValueError):decode_leaves(m,b,c)

    def test_reordered_output(self):
        m,b,c=self.fixture()
        with self.assertRaises(ValueError):decode_leaves(m,b,c[::-1])

    def test_partial_payload_or_output(self):
        m,b,c=self.fixture()
        with self.assertRaises(ValueError):decode_leaves(m,b[:-1],c)
        with self.assertRaises(ValueError):decode_leaves(m,b,c[:-1])

    def test_bounds_and_hash(self):
        m,b,c=self.fixture();m['rows'][0]['local_ordinal']=504
        with self.assertRaises(ValueError):decode_leaves(m,b,c)
        m,b,c=self.fixture();b[-1]^=1
        with self.assertRaises(ValueError):decode_leaves(m,b,c)
        m,b,c=self.fixture();m['record_count']=505
        with self.assertRaises(ValueError):decode_leaves(m,b,c)


if __name__=='__main__':unittest.main()
