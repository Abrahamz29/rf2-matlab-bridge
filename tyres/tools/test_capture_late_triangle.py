import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from capture_late_triangle import decode_epoch,validate_directory


class LateTriangleTests(unittest.TestCase):
    def epoch(self,phase,entries,**extra):
        raw=bytearray();ranges=[]
        for address,data,label in entries:ranges.append(dict(address=hex(address),size=len(data),offset=len(raw),label=label));raw.extend(data)
        return dict(phase=phase,runtime='0x10000',thread=1,frame='0x20000',ordinal=0,primitive='0x40000',
                    ranges=ranges,total_bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),**extra),raw

    def output(self,n=1,index=3):
        entries=[(0x10000+0xdb8,struct.pack('<2Q',0x50000,0x50000+n*64),'output'),(0x10000+0x700,struct.pack('<I',504),'count')]
        if n:entries.append((0x50000,struct.pack('<I4x7d',index,.01,1.,2.,3.,0.,1.,0.)*n,'records'))
        return self.epoch('triangle_output',entries,record_count=n)

    def test_nonempty_record(self):
        m,b=self.output();v=decode_epoch(m,b);self.assertEqual(v['candidates'][0]['point'],(1.,2.,3.))

    def test_empty_output_is_valid(self):
        self.assertEqual(decode_epoch(*self.output(0))['record_count'],0)

    def test_invalid_pool_id(self):
        with self.assertRaises(ValueError):decode_epoch(*self.output(index=504))

    def test_tampered_bytes(self):
        m,b=self.output();b[-1]^=1
        with self.assertRaises(ValueError):decode_epoch(m,b)

    def test_empty_list_persists_successfully(self):
        m,b=self.epoch('empty_list',[(0x10000+0xda0,struct.pack('<2Q',0,0),'empty list')])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'empty_list.bin').write_bytes(b);(p/'empty_list-ranges.json').write_text(json.dumps(m))
            (p/'completion.json').write_text(json.dumps(dict(result='empty_triangle_list',empty_triangles=0)))
            self.assertEqual(validate_directory(p,'0x10000')['result'],'empty_triangle_list')

    def test_nonempty_list_cannot_claim_empty(self):
        m,b=self.epoch('empty_list',[(0x10000+0xda0,struct.pack('<2Q',0x30000,0x30008),'list')])
        with self.assertRaises(ValueError):decode_epoch(m,b)

    def test_source_vertex_pointer_derivation(self):
        entries=[(0x10000+0xda0,struct.pack('<2Q',0x30000,0x30008),'list'),(0x30000,struct.pack('<Q',0x40000),'member'),
                 (0x40000,struct.pack('<3I',0,1,2),'indices'),(0x60098,struct.pack('<Q',0x70000),'vertex allocation pointer')]
        positions=[]
        for j in range(3):positions.append(hex(0x70018+j*64));entries.append((0x70018+j*64,struct.pack('<3d',j,0.,0.),'position'))
        m,b=self.epoch('triangle_input',entries,positions=positions)
        self.assertEqual(decode_epoch(m,b)['vertex_indices'],(0,1,2))
        m['positions'][0]='0x70020'
        with self.assertRaises(ValueError):decode_epoch(m,b)


if __name__=='__main__':unittest.main()
